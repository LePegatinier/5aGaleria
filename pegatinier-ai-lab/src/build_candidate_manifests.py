#!/usr/bin/env python3
"""Build review-only dataset manifests from the 5a Galeria public archive index.

This script does NOT grant training permission. Every row remains pending until
a human verifies rights, consent, attribution, label and split assignment.
"""
import argparse
import csv
import json
from pathlib import Path

FIELDS = [
    "image_path", "source", "record_id", "group_id", "source_label",
    "class_label", "split", "rights_status", "training_consent", "attribution",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive-json", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()

    archive = json.loads(args.archive_json.read_text(encoding="utf-8"))
    taxonomy_path = Path(__file__).parents[1] / "configs/classes.json"
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    mapping = taxonomy.get("source_label_mapping", {})

    args.output_dir.mkdir(parents=True, exist_ok=True)
    archive_rows = []
    for record in archive.get("records", []):
        record_id = str(record.get("expediente") or record.get("titulo") or "").strip()
        image_path = str(record.get("imagen") or "").strip()
        source_label = str(record.get("tecnica") or record.get("tipo_formato") or "").strip()
        if not record_id or not image_path:
            continue
        archive_rows.append({
            "image_path": image_path,
            "source": "5a_galeria",
            "record_id": record_id,
            # Provisional only: curator must merge IDs for multiple photos of the same work/session.
            "group_id": record_id,
            "source_label": source_label,
            "class_label": mapping.get(source_label, ""),
            "split": "",
            "rights_status": "pending",
            "training_consent": "false",
            "attribution": "",
        })

    archive_csv = args.output_dir / "manifest_5a_candidates.csv"
    with archive_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(archive_rows)

    nkg_csv = args.output_dir / "manifest_nicollage_kg_template.csv"
    with nkg_csv.open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerow(FIELDS)

    unmapped = sorted({row["source_label"] for row in archive_rows if not row["class_label"]})
    summary = {
        "archive_version": archive.get("version"),
        "archive_records_with_images": len(archive_rows),
        "archive_candidate_manifest": archive_csv.name,
        "nicollage_kg_template": nkg_csv.name,
        "all_archive_rows_pending_rights_and_consent": True,
        "all_splits_unassigned": True,
        "unmapped_source_labels_for_human_review": unmapped,
        "training_ready": False,
        "warning": "Public archive status is not a training licence. Do not train until every row has documented rights clearance, explicit training consent, attribution, a reviewed class label and a group-safe split."
    }
    (args.output_dir / "candidate-summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
