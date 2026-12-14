# Dataset bootstrap — mixed source

## What the bootstrap creates

Run `src/build_candidate_manifests.py` against a copy of the public archive index. It creates:
- `manifest_5a_candidates.csv`: one review-only row per archive record with an image.
- `manifest_nicollage_kg_template.csv`: header-only intake sheet for artist-supplied photographs.
- `candidate-summary.json`: counts and unmapped labels.

All 5a Galeria rows intentionally start with `rights_status=pending`, `training_consent=false`, blank split and blank attribution. The fact that a record is public or that the archive credits an artist is not by itself permission to train a model.

## Build the candidate sheets

From the repository root:

```bash
python pegatinier-ai-lab/src/build_candidate_manifests.py \
  --archive-json data/archivo.json \
  --output-dir /path/to/private-curation
```

## Add Nicollage_Kg photographs

Place only photographs you supply for this project in a private folder, for example `images/nicollage_kg/`. Add one row per image to `manifest_nicollage_kg_template.csv`:
- `source=nicollage_kg`
- unique `record_id`
- `group_id` shared by multiple photographs of the same artwork/session
- `source_label` as your original description
- `class_label` chosen from `configs/classes.json` after review
- `rights_status=cleared` only after confirming the rights basis
- `training_consent=true` only after explicitly approving training use
- attribution text
- split assigned by artwork/group, never by individual image

The current connected context does not contain a bulk export of your personal Instagram photographs or camera roll. Do not scrape Instagram. Upload a ZIP or a curated folder through the conversation or place it in a private Kaggle Dataset that you control.

## Curatorial review checklist

For each candidate:
1. Confirm the image is the intended original, not a thumbnail or web derivative.
2. Confirm who owns or controls the relevant rights and document the basis for training.
3. Confirm explicit permission for this model-training use.
4. Verify the technique label; retain original wording in `source_label`.
5. Group alternate angles, crops, repeated sightings and the same artwork together.
6. Assign train/val/test by group. Keep test data untouched until final evaluation.
7. Remove unnecessary GPS/EXIF and avoid faces, plates and precise private-location data.

Only after all checks are complete should the merged manifest be passed to `prepare_dataset.py`. That validator rejects pending rights, missing consent, missing attribution, invalid labels, missing splits, duplicate bytes and group leakage.
