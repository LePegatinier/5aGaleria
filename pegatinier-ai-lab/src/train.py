#!/usr/bin/env python3
"""Train a baseline ResNet18 classifier on CPU/CUDA or an eight-core XLA TPU."""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from torch import nn
from torch.utils.data import DataLoader, Dataset, DistributedSampler
from torchvision import models, transforms

CLASSES_PATH = Path(__file__).parents[1] / "configs/classes.json"


class ManifestDataset(Dataset):
    def __init__(self, frame: pd.DataFrame, image_root: Path, class_to_idx: dict, train: bool):
        self.frame = frame.reset_index(drop=True)
        self.image_root = image_root
        self.class_to_idx = class_to_idx
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.RandomHorizontalFlip() if train else transforms.Lambda(lambda x: x),
            transforms.ColorJitter(0.15, 0.15, 0.15, 0.05) if train else transforms.Lambda(lambda x: x),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ])

    def __len__(self):
        return len(self.frame)

    def __getitem__(self, index):
        row = self.frame.iloc[index]
        image = Image.open(self.image_root / row.image_path).convert("RGB")
        return self.transform(image), self.class_to_idx[row.class_label]


def seed_everything(seed: int):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def make_model(num_classes: int, pretrained: bool):
    weights = models.ResNet18_Weights.DEFAULT if pretrained else None
    model = models.resnet18(weights=weights)
    model.fc = nn.Linear(model.fc.in_features, num_classes)
    return model


def evaluate(model, loader, device):
    model.eval()
    y_true, y_pred = [], []
    with torch.no_grad():
        for images, labels in loader:
            images = images.to(device)
            logits = model(images)
            y_true.extend(labels.numpy().tolist())
            y_pred.extend(logits.argmax(1).cpu().numpy().tolist())
    return y_true, y_pred


def run_standard(args, frame, classes):
    device = torch.device("cuda" if args.backend == "auto" and torch.cuda.is_available() else "cpu")
    seed_everything(args.seed)
    train_ds = ManifestDataset(frame[frame.split == "train"], args.image_root, classes, True)
    val_ds = ManifestDataset(frame[frame.split == "val"], args.image_root, classes, False)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=args.workers)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=args.workers)
    model = make_model(len(classes), args.pretrained).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    criterion = nn.CrossEntropyLoss()
    best = -1.0
    for epoch in range(args.epochs):
        model.train()
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            loss = criterion(model(images), labels)
            loss.backward()
            optimizer.step()
        y_true, y_pred = evaluate(model, val_loader, device)
        score = accuracy_score(y_true, y_pred)
        print(f"epoch={epoch+1} val_accuracy={score:.4f}")
        if score > best:
            best = score
            save_checkpoint(model, args, classes, score)
    return best


def _xla_worker(index, args, frame, classes):
    import torch_xla.core.xla_model as xm
    import torch_xla.distributed.parallel_loader as pl
    import torch_xla.distributed.xla_multiprocessing as xmp

    seed_everything(args.seed)
    device = xm.xla_device()
    class_to_idx = classes
    train_ds = ManifestDataset(frame[frame.split == "train"], args.image_root, class_to_idx, True)
    val_ds = ManifestDataset(frame[frame.split == "val"], args.image_root, class_to_idx, False)
    train_sampler = DistributedSampler(train_ds, num_replicas=xm.xrt_world_size(), rank=xm.get_ordinal(), shuffle=True)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, sampler=train_sampler, num_workers=0)
    val_sampler = DistributedSampler(val_ds, num_replicas=xm.xrt_world_size(), rank=xm.get_ordinal(), shuffle=False)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, sampler=val_sampler, num_workers=0)
    train_loader = pl.MpDeviceLoader(train_loader, device)
    val_loader = pl.MpDeviceLoader(val_loader, device)
    model = make_model(len(classes), args.pretrained).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    criterion = nn.CrossEntropyLoss()
    best = -1.0
    for epoch in range(args.epochs):
        train_sampler.set_epoch(epoch)
        model.train()
        for images, labels in train_loader:
            optimizer.zero_grad()
            loss = criterion(model(images), labels)
            loss.backward()
            xm.optimizer_step(optimizer)
        model.eval()
        local = []
        with torch.no_grad():
            for images, labels in val_loader:
                pred = model(images).argmax(1)
                local.extend((int(a), int(b)) for a, b in zip(labels.cpu().tolist(), pred.cpu().tolist()))
        gathered = xm.mesh_reduce("val_predictions", local, lambda parts: [item for part in parts for item in part])
        if xm.is_master_ordinal():
            y_true = [x[0] for x in gathered]
            y_pred = [x[1] for x in gathered]
            score = accuracy_score(y_true, y_pred)
            print(f"epoch={epoch+1} val_accuracy={score:.4f}")
            if score > best:
                best = score
                save_checkpoint(model, args, classes, score)
        best = xm.mesh_reduce("best_score", best, lambda values: max(values))
    return best


def save_test_report(args, classes, y_true, y_pred):
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
    report = {
        "test_accuracy": float(accuracy_score(y_true, y_pred)),
        "classification_report": classification_report(
            y_true, y_pred, labels=list(range(len(classes))),
            target_names=list(classes.keys()), output_dict=True, zero_division=0
        ),
        "confusion_matrix": confusion_matrix(
            y_true, y_pred, labels=list(range(len(classes)))
        ).tolist(),
        "test_support": int(len(y_true)),
        "human_review_required": True,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "test_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def save_checkpoint(model, args, classes, score):
    args.output_dir.mkdir(parents=True, exist_ok=True)
    torch.save({
        "state_dict": {key: value.detach().cpu() for key, value in model.state_dict().items()},
        "classes": list(classes.keys()),
        "input_size": 224,
        "architecture": "resnet18",
        "validation_accuracy": float(score),
        "seed": args.seed,
    }, args.output_dir / "best.pt")
    (args.output_dir / "metrics.json").write_text(json.dumps({
        "validation_accuracy": float(score),
        "epochs": args.epochs,
        "architecture": "resnet18",
        "classes": list(classes.keys()),
    }, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--image-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--backend", choices=["auto", "cpu", "cuda", "xla"], default="auto")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--lr", type=float, default=0.0003)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--pretrained", action="store_true")
    args = parser.parse_args()
    if args.epochs < 1 or args.batch_size < 1:
        parser.error("epochs and batch-size must be positive")
    frame = pd.read_csv(args.manifest)
    classes_list = json.loads(CLASSES_PATH.read_text(encoding="utf-8"))["classes"]
    present = sorted(frame.class_label.unique().tolist())
    unknown = set(present) - set(classes_list)
    if unknown:
        parser.error(f"Unknown classes in manifest: {sorted(unknown)}")
    classes = {name: index for index, name in enumerate([name for name in classes_list if name in present])}
    if not {"train", "val", "test"}.issubset(set(frame.split)):
        parser.error("Manifest must contain train, val and test splits")
    if args.backend == "xla":
        import torch_xla.distributed.xla_multiprocessing as xmp
        xmp.spawn(_xla_worker, args=(args, frame, classes), nprocs=8, start_method="fork")
    else:
        run_standard(args, frame, classes)
    print("Training finished. Evaluate the held-out test split before release; validation accuracy is not a release metric.")


if __name__ == "__main__":
    main()
