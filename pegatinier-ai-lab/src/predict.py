#!/usr/bin/env python3
"""Run an assistive single-image prediction from a trained checkpoint."""
import argparse
import json
from pathlib import Path

import torch
from PIL import Image
from torchvision import models, transforms
from torch import nn


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--top-k", type=int, default=3)\n    parser.add_argument("--threshold", type=float, default=0.65)
    args = parser.parse_args()
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
    classes = checkpoint["classes"]
    model = models.resnet18(weights=None)
    model.fc = nn.Linear(model.fc.in_features, len(classes))
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    transform = transforms.Compose([
        transforms.Resize((224, 224)), transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    with Image.open(args.image) as image:
        tensor = transform(image.convert("RGB")).unsqueeze(0)
    with torch.no_grad():
        probabilities = torch.softmax(model(tensor), dim=1)[0]
    k = min(max(args.top_k, 1), len(classes))
    values, indices = probabilities.topk(k)
    print(json.dumps({
        "status": "human_review_required",
        "model": "PEGATINIER AI LAB / ResNet18 baseline",
        "predictions": [{"class": classes[int(i)], "confidence": float(v)} for v, i in zip(values, indices)],
        "warning": "Predictions are proposals, not verified facts or StrataScore certification.",\n        "abstention_threshold": args.threshold
    }, indent=2))


if __name__ == "__main__":
    main()
