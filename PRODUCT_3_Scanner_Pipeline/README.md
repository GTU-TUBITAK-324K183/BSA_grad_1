# Stage 3 -- Greenwashing Scanner Pipeline

**Role in Pipeline**: Third stage -- the "Detective". Processes normalized Parquet data through a Vision-Language Model (LLaVA) to identify potential greenwashing evidence in corporate sustainability reports. Optimized for **high recall** (cast a wide net, miss nothing).

## What It Does

For each report, the Scanner:

1. Loads normalized blocks from Parquet files (from Stage 2)
2. Extracts the Table of Contents for structural context
3. Analyzes every image against its surrounding text using LLaVA
4. Scores each image on relevance (0-10), confidence (1-10), and stock quality (1-10)
5. Runs layout analysis (prominence + AI intent classification)
6. Aggregates findings into a greenwashing risk assessment

Output: `{ReportName}_report.json` files containing per-image analysis and an overall risk score.

## Architecture

### Sliding Context Window

The Scanner uses a 3-page context window for each image:

```
Previous Page Text + Current Page Text + Next Page Text
                         |
                    Target Image
                         |
                    LLaVA Analysis
```

This intentionally broad context window maximizes recall -- the model can "see" text from adjacent pages that may reference the image. The trade-off is potential hallucination, which Stage 4 (Auditor) corrects for.

### Scoring Pipeline

Each image goes through two parallel analysis tracks:

```
Image + Text Context
        |
        ├── Semantic Analysis (LLaVA) ──> relevance_score_page, relevance_score_context
        |                                  confidence_score, stock_score
        |
        └── Layout Analysis
            ├── WeightedProminence ──> size_score, position_score (deterministic)
            └── ContextualIntent ──> role classification via LLM (AI-based)
                                     (HERO_HEADER, MAIN_FIGURE, SIDEBAR_SUPPORT, DECORATION_ICON)
```

The two tracks produce an **amplified score** that combines semantic relevance with visual prominence.

### Parallel Processing

Image analysis is parallelized using `ThreadPoolExecutor` (default: 4 workers) to match Ollama's `OLLAMA_NUM_PARALLEL` setting for optimal throughput.

## Project Structure

```
PRODUCT_3_Scanner_Pipeline/
├── main.py                         # Tkinter GUI entry point
├── src/
│   ├── pipeline.py                 # Batch processing orchestrator
│   ├── image_analyzer.py           # LLaVA prompt engineering + JSON parsing
│   ├── layout_analyzer.py          # WeightedProminence + ContextualIntent
│   ├── data_loader.py              # Parquet reader -> ReportBlock dataclass
│   ├── toc_extractor.py            # Table of Contents page detection
│   ├── greenwashing_detector.py    # Risk score aggregation via Llama 3
│   └── __init__.py
└── requirements.txt
```

## Prerequisites

- Python 3.10+
- **Ollama** running locally with `llava` model pulled:
  ```bash
  ollama serve          # Start Ollama server
  ollama pull llava     # Download LLaVA model
  ```
- Input data: `*_normalized_blocks.parquet` files (from Stage 2)

## Installation

```bash
pip install -r requirements.txt
```

Dependencies: `requests`, `pandas`, `Pillow`, `scikit-learn`, `numpy`, `pyarrow`

## Usage

### GUI Mode

```bash
python main.py
```

1. Click **Select Folder** -- choose the directory containing `*_normalized_blocks.parquet` files
2. Optionally load a **Company Summary JSON** (maps company names to text descriptions)
3. Click **Start Processing**
4. Results are saved to a `results/` directory alongside the input data

### CLI Mode

```bash
python -m src.pipeline --data_dir path/to/parquets --output_dir path/to/results --summary_file companysummary.json
```

Optional: `--limit N` to process only the first N reports.

## Output Format

Each report produces a `{ReportName}_report.json`:

```json
{
    "greenwashing_risk_score": 0.35,
    "risk_level": "Medium",
    "reasoning": "...",
    "flagged_sections": ["Section 5", "Section 12"],
    "processing_duration_seconds": 142.5,
    "image_details": [
        {
            "block_id": "CompanyName_IR_2023-P5-B30",
            "page_idx": 5,
            "image_description": "Bar chart showing CO2 emissions over 5 years",
            "confidence_score": 9,
            "relevance_score_page": 8,
            "relevance_score_context": 9,
            "stock_score": 2,
            "reasoning": "Contains specific numerical data...",
            "method1_prominence_score": 0.72,
            "method1_adjusted_score": 6.88,
            "method2_intent_score": 0.80,
            "method2_adjusted_score": 7.20
        }
    ]
}
```

### Score Interpretation

| Score Field | Range | Meaning |
|-------------|-------|---------|
| `relevance_score_page` | 0-10 | How relevant the image is to text on the same page |
| `relevance_score_context` | 0-10 | How relevant the image is to the 3-page context window |
| `stock_score` | 1-10 | How "generic/stock photo-like" the image is (high = bad) |
| `confidence_score` | 1-10 | Model's self-reported confidence |
| `method1_adjusted_score` | 0-10 | Relevance weighted by layout prominence (deterministic) |
| `method2_adjusted_score` | 0-10 | Relevance weighted by AI-classified intent |

## Configuration

The Scanner supports a bundled Ollama instance for portable deployment. When running from a PyInstaller build, it automatically looks for `ollama.exe` in `_internal/ollama/` and starts it on port 11499 to avoid conflicts with a system-installed Ollama.

For development, it connects to the default Ollama endpoint at `http://localhost:11434`.

## Next Step

Feed the output `_report.json` files into [Stage 4 (Independent Auditor)](../PRODUCT_4_Independent_Auditor/) for verification.
