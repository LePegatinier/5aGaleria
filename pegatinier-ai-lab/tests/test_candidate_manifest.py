import json
import subprocess
import sys
from pathlib import Path


def test_candidate_builder_never_grants_training_permission(tmp_path):
    root = Path(__file__).parents[1]
    archive = tmp_path / "archivo.json"
    archive.write_text(json.dumps({
        "version": "test",
        "records": [
            {"expediente": "5a-000001", "imagen": "assets/archive/a.jpg", "tecnica": "Sticker"},
            {"expediente": "5a-000002", "imagen": "assets/archive/b.jpg", "tecnica": "Etiqueta no mapeada"},
        ]
    }), encoding="utf-8")
    output = tmp_path / "out"
    subprocess.run([
        sys.executable, str(root / "src/build_candidate_manifests.py"),
        "--archive-json", str(archive), "--output-dir", str(output)
    ], check=True, capture_output=True, text=True)
    import csv
    with (output / "manifest_5a_candidates.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 2
    assert all(row["rights_status"] == "pending" for row in rows)
    assert all(row["training_consent"] == "false" for row in rows)
    assert all(row["split"] == "" for row in rows)
    assert rows[0]["class_label"] == "sticker"
    assert rows[1]["class_label"] == ""
    summary = json.loads((output / "candidate-summary.json").read_text(encoding="utf-8"))
    assert summary["training_ready"] is False
