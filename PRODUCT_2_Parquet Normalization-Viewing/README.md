# Stage 2 -- Parquet Normalization and Viewing

**Role in Pipeline**: Second stage -- transforms raw MinerU parser output into normalized, analysis-ready Apache Parquet files. Also generates Label Studio annotation tasks for manual review workflows.

## What It Does

Reads the structured JSON output from [Stage 1 (MinerU Parser)](../PRODUCT_1_MinerU_Parser/) and produces:

1. **`_normalized_blocks.parquet`** -- One row per content block (text, image, table) with embedded image binary data, bounding boxes, and page metadata.
2. **`_normalized_relations.parquet`** -- Weak-supervision links between visual elements and their captions/references, generated via heuristics (sequential matching, regex-based reference detection).
3. **`_normalized_labelstudio.jsonl`** -- Pre-annotated tasks for Label Studio, useful for manual quality review.

These Parquet files are the standard input format for [Stage 3 (Scanner)](../PRODUCT_3_Scanner_Pipeline/) and [Stage 4 (Auditor)](../PRODUCT_4_Independent_Auditor/).

## Key Design Decisions

- **Self-contained Parquet files**: Raw image bytes are embedded in the `image_data` column, making each Parquet file fully portable without external file dependencies. This simplifies data loading for downstream ML pipelines (e.g., CLIP training).
- **Weak supervision labels**: Caption-to-image links are generated automatically using heuristics (the text block immediately following a visual block, and regex matches for "Figure N" / "Table N" patterns). These are not ground truth -- they're starting labels suitable for model bootstrapping.

## Project Structure

```
PRODUCT_2_Parquet Normalization-Viewing/
├── report_normalization/
│   ├── __init__.py                 # Public API exports
│   ├── normalizer.py               # Blocks/Relations generation + Label Studio tasks
│   └── pdf_processor.py            # PyMuPDF-based text and image extraction
├── DATA_SCHEMA.md                  # Detailed Parquet schema documentation
├── requirements.txt
└── README.md
```

## Prerequisites

- Python 3.10+
- Input data: MinerU-processed report directories (each containing an `auto/` subdirectory with `*_content_list.json`, `*_middle.json`, and `images/`)

## Installation

```bash
pip install -r requirements.txt
```

Dependencies: `pymupdf`, `pandas`, `pyarrow`

## Usage

### Processing a Single PDF Directly

If you have a raw PDF and want to skip Stage 1 (MinerU), this module includes a built-in PyMuPDF-based extractor:

```python
from report_normalization import process_pdf_to_mineru_format

# Extracts text blocks and images into MinerU-compatible structure
process_pdf_to_mineru_format("report.pdf", "output/ReportName")
```

### Batch Normalization (Primary Use Case)

Process a directory of pre-parsed reports (output from Stage 1):

```python
from report_normalization import normalize_report_batch

results = normalize_report_batch(
    input_dir="path/to/parsed_reports",    # Contains subdirectories with auto/ folders
    output_dir="path/to/parquet_output"
)

for r in results:
    print(f"{r['report']}: {r['status']} ({r.get('blocks_count', 0)} blocks)")
```

### Programmatic Access

```python
from report_normalization import process_report_data, generate_label_studio_task

# Process a single report directory
blocks_df, relations_df = process_report_data("path/to/ReportName")

# Generate Label Studio annotations
task = generate_label_studio_task(blocks_df, "ReportName")
```

## Data Schema

See [DATA_SCHEMA.md](DATA_SCHEMA.md) for detailed column-level documentation.

### Blocks Table Summary

| Column | Type | Description |
|--------|------|-------------|
| `doc_id` | string | Document identifier (from folder name) |
| `block_id` | string | Unique block ID: `{doc_id}-P{page}-B{index}` |
| `page_idx` | int | 0-indexed page number |
| `type` | string | `text`, `image`, `table`, or `equation` |
| `bbox_normalized` | list[float] | Bounding box in 0--1000 coordinate system |
| `content_text` | string | Text content of the block |
| `is_visual` | bool | True for image/table/equation blocks |
| `img_path` | string | Relative path to extracted image file |
| `image_data` | bytes | Raw image binary (embedded) |

### Relations Table Summary

| Column | Type | Description |
|--------|------|-------------|
| `source_block_id` | string | Visual block (image/table) |
| `target_block_id` | string | Related text block |
| `relation_type` | string | `caption` or `explicit_reference` |
| `is_positive` | bool | Weak positive label (always True) |

## Integration with CLIP/VLM Training

The `DATA_SCHEMA.md` file includes a complete Python code snippet for creating `(image, caption_text)` pairs from the Parquet files, ready for CLIP-style training.
