import importlib.util
from pathlib import Path

import pandas as pd
from PIL import Image

SCRIPT = Path(__file__).parents[1] / "src/prepare_dataset.py"
SPEC = importlib.util.spec_from_file_location("prepare_dataset", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_admission_requires_consent_and_rights(tmp_path):
    image_root = tmp_path / "images"
    image_root.mkdir()
    Image.new("RGB", (16, 16), "white").save(image_root / "one.png")
    csv_path = tmp_path / "manifest.csv"
    pd.DataFrame([{
        "image_path": "one.png", "source": "nicollage_kg", "record_id": "N1",
        "group_id": "G1", "class_label": "sticker", "split": "train",
        "rights_status": "pending", "training_consent": "false", "attribution": "NKG"
    }]).to_csv(csv_path, index=False)
    classes = Path(__file__).parents[1] / "configs/classes.json"
    try:
        MODULE.validate(csv_path, image_root, classes, tmp_path / "out")
        assert False, "non-cleared image should be rejected"
    except ValueError as exc:
        assert "rights/consent not cleared" in str(exc)


def test_group_leakage_is_rejected(tmp_path):
    image_root = tmp_path / "images"
    image_root.mkdir()
    Image.new("RGB", (16, 16), "white").save(image_root / "one.png")
    Image.new("RGB", (16, 16), "black").save(image_root / "two.png")
    rows = []
    for name, split in [("one.png", "train"), ("two.png", "test")]:
        rows.append({
            "image_path": name, "source": "nicollage_kg", "record_id": name,
            "group_id": "SAME-WORK", "class_label": "sticker", "split": split,
            "rights_status": "cleared", "training_consent": "true", "attribution": "NKG"
        })
    csv_path = tmp_path / "manifest.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    classes = Path(__file__).parents[1] / "configs/classes.json"
    try:
        MODULE.validate(csv_path, image_root, classes, tmp_path / "out")
        assert False, "cross-split group should be rejected"
    except ValueError as exc:
        assert "crosses dataset splits" in str(exc)
