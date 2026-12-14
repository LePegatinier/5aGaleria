# PEGATINIER AI LAB™ — Phase 1

Independent computer-vision workspace for the 5a Galeria archive and Nicollage_Kg's contributed photographs. This package is deliberately isolated from the static production website and from the Notion publication workflow.

## Phase 1 objective

Build a reproducible, auditable image-classification pipeline for street-art intervention techniques. The first model is an assistive classifier; it does not certify authorship, authenticity, artistic quality, legality, or StrataScore.

## Architecture

- **Source systems:** published 5a Galeria archive exports + separately contributed Nicollage_Kg images.
- **Admission gate:** CSV manifest with explicit rights clearance, training consent, attribution, labels and group IDs.
- **Training:** PyTorch; Kaggle TPU v5e-8 via PyTorch/XLA, with CPU/CUDA fallback.
- **Artifacts:** versioned checkpoint, class map, metrics and dataset fingerprint.
- **Integration boundary:** inference output is a proposal for human review. No writes to Notion, archive JSON, StrataScore or production website in Phase 1.

## Repository layout

- `data/manifest.template.csv` — metadata template; no image files are committed.
- `configs/classes.json` — controlled first-phase taxonomy.
- `src/prepare_dataset.py` — validates rights, labels, files and split hygiene.
- `src/train.py` — training and evaluation.
- `src/predict.py` — local inference.
- `tests/` — admission-gate tests.
- `notebooks/kaggle_tpu_v5e8.ipynb` — Kaggle setup and execution.
- `model-card/README.md` — intended use and limitations.

## Dataset contract

One row per image in the curated CSV:

`image_path,source,record_id,group_id,class_label,split,rights_status,training_consent,attribution`

Allowed sources: `5a_galeria`, `nicollage_kg`.
Allowed splits: `train`, `val`, `test`.
Only `rights_status=cleared` and `training_consent=true` are admitted. All images from the same `group_id` must stay in one split to prevent near-duplicate leakage.

The public `data/archivo.json` is a discovery/index source, not a blanket training licence. Curate a separate manifest and include only images whose rights and consent have been checked.

## Local / Kaggle run

Install dependencies:

```bash
pip install -r pegatinier-ai-lab/requirements.txt
```

Prepare the dataset (images and CSV are supplied through a private Kaggle Dataset or mounted input):

```bash
python pegatinier-ai-lab/src/prepare_dataset.py \
  --csv /kaggle/input/pegatinier-dataset/manifest.csv \
  --image-root /kaggle/input/pegatinier-dataset \
  --output /kaggle/working/pegatinier-prepared
```

Train on TPU v5e-8:

```bash
python pegatinier-ai-lab/src/train.py \
  --manifest /kaggle/working/pegatinier-prepared/manifest.csv \
  --image-root /kaggle/input/pegatinier-dataset \
  --output-dir /kaggle/working/pegatinier-model \
  --backend xla --epochs 10 --batch-size 16
```

For CPU/CUDA smoke tests use `--backend auto`. The XLA path uses eight workers where the Kaggle TPU runtime exposes an eight-core v5e-8 topology. Do not infer TPU availability from the notebook label alone; verify runtime initialization.

Predict:

```bash
python pegatinier-ai-lab/src/predict.py \
  --checkpoint /kaggle/working/pegatinier-model/best.pt \
  --image /path/to/authorized-image.jpg
```

## Release gates

A model is not production-approved merely because training completes. Before any live integration:
1. Rights/consent audit and documented dataset version.
2. Grouped train/validation/test split, no leakage.
3. Human-reviewed labels and class balance report.
4. Held-out test metrics, per-class precision/recall/F1 and confusion matrix.
5. Calibration and abstention threshold reviewed.
6. Model card, reproducibility record and human-review workflow.
7. Explicit approval for API/web integration and any production write.

The current archive snapshot has 33 records and 99 image files. That is an initial audit surface, not sufficient evidence for a reliable multi-class production model. No model weights are shipped by this commit.
