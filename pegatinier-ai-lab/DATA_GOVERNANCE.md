# Data governance — PEGATINIER AI LAB™

## Non-negotiable admission rules

A public URL, public archive entry, social-media post or possession of a copy does not by itself establish permission to train a model.

Every image must have:
- an identifiable source and record/group identifier;
- a documented rights basis recorded by the project owner;
- explicit training consent where required;
- attribution text or a documented reason why attribution is unavailable;
- a human-verified class label.

The pipeline admits only rows with `rights_status=cleared` and `training_consent=true`. Rows that fail the gate are rejected, not silently included.

## Source separation

- `5a_galeria`: images exported from the public archive only after the rights holder / uploader status and training permission have been checked.
- `nicollage_kg`: photographs supplied by the artist and explicitly cleared for this training purpose.
- Do not scrape Instagram, Notion, Tally, private accounts or third-party sites.
- Do not use Notion API credentials or modify the Notion → GitHub sync workflow for dataset ingestion.

## Personal data and location

Do not include faces, license plates, precise private addresses, EXIF GPS or other personal data unless there is a documented lawful basis and a necessity review. Strip EXIF metadata from training copies. Keep the original archive intact.

## Dataset security

Keep raw photographs and the full manifest in a private Kaggle Dataset or controlled storage. Do not commit raw images, API keys, access tokens, private URLs or personal data to this repository. Store only non-sensitive code, schema and documentation here.

## Labeling and provenance

Use the controlled taxonomy in `configs/classes.json`. Ambiguous images should be labeled `uncertain` in the curation tool and excluded from supervised training until adjudicated; `uncertain` is not a model class. Keep the source record ID and attribution with every image.

Split by `group_id` (same artwork, same wall, same photo session or near-duplicate set) so related images cannot cross train/validation/test boundaries.

## Governance of outputs

Predictions are suggestions, not facts. Human review is mandatory before publishing a classification. The model must never infer authorship, ownership, legality, permission, quality or StrataScore certification. No automated changes to the 5a Galeria archive or StrataScore are permitted in Phase 1.
