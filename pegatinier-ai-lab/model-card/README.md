# Model card — PEGATINIER AI LAB / Phase 1

## Intended use
Assistive classification of urban-art intervention photographs by visible technique, for internal research and human-reviewed archival enrichment.

## Out of scope
Authorship attribution, identity recognition, ownership, legality, permission assessment, artistic quality, authenticity, automatic moderation, and StrataScore™ certification.

## Model
Baseline architecture: ResNet18, single-label image classification. Training implementation supports PyTorch/XLA multi-process execution on an eight-core TPU runtime and CPU/CUDA fallback.

## Data
No training data or model weights are included in this repository. Only separately curated images with recorded rights clearance, training consent, attribution and human-verified labels may be used. Dataset source mix and fingerprint are recorded at preparation time.

## Evaluation
Report held-out test accuracy, macro-F1, per-class precision/recall/F1, confusion matrix, class support and calibration. Do not release a model with unreviewed labels, split leakage, inadequate class support or materially uneven performance.

## Known limitations
The current 5a Galeria snapshot contains only 33 archive records. This is not sufficient by itself to establish reliable performance across the full taxonomy. Domain shift, uneven class frequencies, image quality, wall context, weathering and multiple interventions in one photograph may affect predictions.

## Human oversight
Every prediction must be reviewed by a person before it is added to an archival record. The model must abstain or be treated as uncertain when confidence is low. A production integration requires a separate approval and an API/security review.
