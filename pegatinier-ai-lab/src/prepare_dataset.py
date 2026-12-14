#!/usr/bin/env python3
"""Validate a curated image manifest before any training data is admitted."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import pandas as pd
from PIL import Image

REQUIRED = {
    "image_path", "source", "record_id", "group_id", "class_label", "split",
    "rights_status", "training_consent", "attribution",
}
SOURCES = {"5a_galeria", "nicollage_kg"}
SPLITS = {"train", "val", "test"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate(csv_path: Path, image_root: Path, classes_path: Path, output: Path) -> dict:
    df = pd.read_csv(csv_path, dtype=str).fillna("")
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"Manifest missing columns: {sorted(missing)}")
    classes = json.loads(classes_path.read_text(encoding="utf-8"))["classes"]
    errors: list[str] = []
    accepted: list[dict] = []
    hashes: dict[str, str] = {}
    groups: dict[str, str] = {}

    for index, row in df.iterrows():
        line = index + 2
        consent = row["training_consent"].strip().lower() in {"true", "yes", "1"}
        if row["rights_status"].strip().lower() != "cleared" or not consent:
            errors.append(f"row {line}: rights/consent not cleared")
            continue
        if row["source"] not in SOURCES:
            errors.append(f"row {line}: unsupported source {row['source']!r}")
            continue
        if row["split"] not in SPLITS:
            errors.append(f"row {line}: invalid split {row['split']!r}")
            continue
        if row["class_label"] not in classes:
            errors.append(f"row {line}: unknown class {row['class_label']!r}")
            continue
        if not row["record_id"].strip() or not row["group_id"].strip() or not row["attribution"].strip():
            errors.append(f"row {line}: record_id, group_id and attribution are required")
            continue
        rel = Path(row["image_path"])
        if rel.is_absolute() or ".." in rel.parts:
            errors.append(f"row {line}: image_path must be a safe relative path")
            continue
        path = (image_root / rel).resolve()
        root = image_root.resolve()
        if root not in path.parents or not path.is_file():
            errors.append(f"row {line}: image not found or outside image root: {rel}")
            continue
        try:
            with Image.open(path) as image:
                image.verify()
        except Exception:
            errors.append(f"row {line}: unreadable image: {rel}")
            continue
        digest = sha256(path)
        if digest in hashes:
            errors.append(f"row {line}: duplicate image bytes also used by {hashes[digest]}")
            continue
        hashes[digest] = row["record_id"]
        group = row["group_id"]
        previous = groups.setdefault(group, row["split"])
        if previous != row["split"]:
            errors.append(f"row {line}: group {group!r} crosses dataset splits")
            continue
        accepted.append({**row.to_dict(), "sha256": digest, "resolved_path": str(path)})

    if errors:
        raise ValueError("Dataset admission failed:\n- " + "\n- ".join(errors))
    frame = pd.DataFrame(accepted)
    if frame.empty:
        raise ValueError("No rows passed the data admission gate.")
    counts = frame.groupby(["split", "class_label"]).size().to_dict()
    for split in SPLITS:
        if split not in set(frame["split"]):
            raise ValueError(f"Missing required split: {split}")
    output.mkdir(parents=True, exist_ok=True)
    frame.drop(columns=["resolved_path"]).to_csv(output / "manifest.csv", index=False)
    summary = {
        "rows": len(frame),
        "sources": frame["source"].value_counts().to_dict(),
        "splits": frame["split"].value_counts().to_dict(),
        "class_counts": {f"{split}/{label}": int(count) for (split, label), count in counts.items()},
        "unique_groups": int(frame["group_id"].nunique()),
        "dataset_fingerprint": hashlib.sha256(
            "".join(sorted(frame["sha256"].tolist())).encode("utf-8")
        ).hexdigest(),
        "rights_gate": "passed",
    }
    (output / "dataset-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--image-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--classes", type=Path, default=Path(__file__).parents[1] / "configs/classes.json")
    args = parser.parse_args()
    validate(args.csv, args.image_root, args.classes, args.output)


if __name__ == "__main__":
    main()
