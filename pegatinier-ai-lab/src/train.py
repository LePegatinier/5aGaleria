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
    def __init__(self, frame, image_root, class_to_idx, train=False):
        self.frame = frame.reset_index(drop=True)
        self.image_root = image_root
        self.class_to_idx = class_to_idx
        ops = [transforms.Resize((224, 224))]
        if train:
            ops.extend([transforms.RandomHorizontalFlip(), transforms.ColorJitter(0.15, 0.15, 0.15, 0.05)])
        ops.extend([
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ])
        self.transform = transforms.Compose(ops)

    def __len__(self):
        return len(self.frame)

    def __getitem__(self, index):
        row = self.frame.iloc[index]
        with Image.open(self.image_root / row.image_path) as image:
            tensor = self.transform(image.convert("RGB"))
        return tensor, self.class_to_idx[row.class_label]


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def make_model(num_classes, pretrained):
    weights = models.ResNet18_Weights.DEFAULT if pretrained else None
    model = models.resnet18(weights=weights)
    model.fc = nn.Linear(model.fc.in_features, num_classes)
    return model


def save_checkpoint(model, args, classes, score):
    args.output_dir.mkdir(parents=True, exist_ok=True)
    state = {key: value.detach().cpu() for key, value in model.state_dict().items()}
    torch.save({
        "state_dict": state,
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


def save_test_report(args, classes, y_true, y_pred):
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
    (args.output_dir / "test_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def collect_predictions(model, loader, device):
    model.eval()
    truth, predictions = [], []
    with torch.no_grad():
        for images, labels in loader:
            logits = model(images.to(device))
            truth.extend(labels.cpu().tolist())
            predictions.extend(logits.argmax(1).cpu().tolist())
    return truth, predictions


def run_standard(args, frame, classes):
    device = torch.device("cuda" if args.backend == "cuda" or (args.backend == "auto" and torch.cuda.is_available()) else "cpu")
    seed_everything(args.seed)
    train_ds = ManifestDataset(frame[frame.split == "train"], args.image_root, classes, True)
    val_ds = ManifestDataset(frame[frame.split == "val"], args.image_root, classes)
    test_ds = ManifestDataset(frame[frame.split == "test"], args.image_root, classes)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=args.workers)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=args.workers)
    test_loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False, num_workers=args.workers)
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
        y_true, y_pred = collect_predictions(model, val_loader, device)
        score = accuracy_score(y_true, y_pred)
        print(f"epoch={epoch + 1} val_accuracy={score:.4f}")
        if score > best:
            best = score
            save_checkpoint(model, args, classes, score)
    checkpoint = torch.load(args.output_dir / "best.pt", map_location=device, weights_only=False)
    model.load_state_dict(checkpoint["state_dict"])
    y_true, y_pred = collect_predictions(model, test_loader, device)
    save_test_report(args, classes, y_true, y_pred)


def _xla_worker(index, args, frame, classes):
    import torch_xla.core.xla_model as xm
    import torch_xla.distributed.parallel_loader as pl

    seed_everything(args.seed)
    device = xm.xla_device()
    world_size, rank = xm.xrt_world_size(), xm.get_ordinal()
    train_ds = ManifestDataset(frame[frame.split == "train"], args.image_root, classes, True)
    val_ds = ManifestDataset(frame[frame.split == "val"], args.image_root, classes)
    test_ds = ManifestDataset(frame[frame.split == "test"], args.image_root, classes)
    train_sampler = DistributedSampler(train_ds, num_replicas=world_size, rank=rank, shuffle=True)
    val_sampler = DistributedSampler(val_ds, num_replicas=world_size, rank=rank, shuffle=False)
    test_sampler = DistributedSampler(test_ds, num_replicas=world_size, rank=rank, shuffle=False)
    train_loader = pl.MpDeviceLoader(DataLoader(train_ds, batch_size=args.batch_size, sampler=train_sampler), device)
    val_loader = pl.MpDeviceLoader(DataLoader(val_ds, batch_size=args.batch_size, sampler=val_sampler), device)
    test_loader = pl.MpDeviceLoader(DataLoader(test_ds, batch_size=args.batch_size, sampler=test_sampler), device)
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
        gathered = xm.mesh_reduce(f"val_predictions_{epoch}", local, lambda parts: [item for part in parts for item in part])
        if xm.is_master_ordinal():
            y_true, y_pred = [x[0] for x in gathered], [x[1] for x in gathered]
            score = accuracy_score(y_true, y_pred)
            print(f"epoch={epoch + 1} val_accuracy={score:.4f}")
            if score > best:
                best = score
                save_checkpoint(model, args, classes, score)
        best = xm.mesh_reduce(f"best_score_{epoch}", best, lambda values: max(values))

    # Evaluate the held-out test split only after selecting the best epoch on validation.
    local_test = []
    with torch.no_grad():
        for images, labels in test_loader:
            pred = model(images).argmax(1)
            local_test.extend((int(a), int(b)) for a, b in zip(labels.cpu().tolist(), pred.cpu().tolist()))
    gathered_test = xm.mesh_reduce("test_predictions", local_test, lambda parts: [item for part in parts for item in part])
    if xm.is_master_ordinal():
        y_true, y_pred = [x[0] for x in gathered_test], [x[1] for x in gathered_test]
        save_test_report(args, classes, y_true, y_pred)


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
    if not {"train", "val", "test"}.issubset(set(frame.split)):
        parser.error("Manifest must contain train, val and test splits")
    classes_list = json.loads(CLASSES_PATH.read_text(encoding="utf-8"))["classes"]
    present = sorted(frame.class_label.unique().tolist())
    unknown = set(present) - set(classes_list)
    if unknown:
        parser.error(f"Unknown classes in manifest: {sorted(unknown)}")
    classes = {name: index for index, name in enumerate(name for name in classes_list if name in present)}
    if len(classes) < 2:
        parser.error("At least two labeled classes are required")
    if args.backend == "xla":
        import torch_xla.distributed.xla_multiprocessing as xmp
        xmp.spawn(_xla_worker, args=(args, frame, classes), nprocs=8, start_method="fork")
    else:
        run_standard(args, frame, classes)
    print("Training finished. Review test_metrics.json and the model card before any release.")


if __name__ == "__main__":
    main()
