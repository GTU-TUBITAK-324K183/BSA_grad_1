# Stage 4 -- Independent Auditor

**Role in Pipeline**: Final stage -- the "Judge". Performs independent, blind verification of the Scanner's findings using the same VLM (LLaVA) but with a stricter persona and narrower context. Produces ground truth labels and quantitative evaluation metrics.

## What It Does

For each report previously processed by [Stage 3 (Scanner)](../PRODUCT_3_Scanner_Pipeline/), the Auditor:

1. Re-analyzes every image independently using a "Strict AI Auditor" prompt
2. Operates on **single-page context only** (no sliding window) to reduce hallucination bias
3. Generates a `_ground_truth.json` with the Judge's independent relevance scores
4. Compares Scanner vs. Auditor scores to produce evaluation metrics

The divergence between Scanner (optimistic) and Auditor (skeptical) scores is itself a greenwashing signal: if the Scanner rates an image highly but the Auditor disagrees, the image may be decorative fluff masquerading as evidence.

## Architecture

### Semi-Isolated Verification

```
Scanner (Stage 3)                    Auditor (Stage 4)
─────────────────                    ──────────────────
3-page context window                Single-page context only
"Find anything relevant"             "Prove it has real data"
High Recall                          High Precision

        └──────── Comparison ────────┘
                     |
            Metrics: F1, MAE, Correlation
            Divergence = Greenwashing Signal
```

### The "Data Exception" Rubric

The Auditor applies a strict scoring rubric:

| Score Range | Category | Examples |
|-------------|----------|----------|
| 0-3 | Generic Stock (Penalized) | People shaking hands, seedlings, globes, smiling models |
| 4-6 | Ambiguous | Could be relevant depending on context |
| 7-10 | Specific Data (Rewarded) | Charts with numbers, branded equipment, maps with labels, facility photos |

The key insight: if an image contains **specific numbers, names, or data**, it is evidence regardless of visual style. A simple bar chart scores higher than a beautiful nature photograph.

## Project Structure

```
PRODUCT_4_Independent_Auditor/
├── main.py                         # Tkinter GUI entry point
├── src/
│   ├── evaluator.py                # Judge prompt, GT generation, sklearn metrics
│   └── __init__.py
├── sanity_check_samples.py         # Manual inspection utility for spot-checking
└── requirements.txt
```

## Prerequisites

- Python 3.10+
- **Ollama** running locally with `llava` model pulled
- **Input data**:
  - `*_report.json` files (from Stage 3 Scanner)
  - `*_normalized_blocks.parquet` files (from Stage 2, for fresh image + text lookup)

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

1. Set **Pipeline Outputs Directory** -- folder containing `*_report.json` files from Stage 3
2. Optionally set **Parquet Directory** -- folder containing `*_normalized_blocks.parquet` files (provides real page text to the Judge, strengthening independence)
3. Click **Run Batch Evaluation**

### CLI Mode

```bash
# Generate ground truth (Judge re-scores all images)
python -m src.evaluator --mode generate --report path/to/report.json --ground_truth path/to/gt.json --parquet path/to/blocks.parquet

# Evaluate Scanner vs. Ground Truth
python -m src.evaluator --mode eval --report path/to/report.json --ground_truth path/to/gt.json
```

### Sanity Check

For manual inspection of Scanner-vs-Auditor agreement on sample reports:

```bash
python sanity_check_samples.py
```

This prints agreement rates and example matches/mismatches for quick qualitative review.

## Output

### Ground Truth File (`_ground_truth.json`)

```json
[
    {
        "block_id": "CompanyName_IR_2023-P5-B30",
        "page_idx": 5,
        "image_description": "Bar chart showing CO2...",
        "model_relevance_page": 8,
        "model_relevance_context": 9,
        "TRUE_relevance_page": 7,
        "TRUE_relevance_context": 8,
        "is_relevant_binary": true,
        "judge_notes": "Judge Reasoning: Contains specific emissions data..."
    }
]
```

### Evaluation Metrics

The batch evaluation prints a summary:

```
========================================
   VLM RELEVANCE EVALUATION REPORT
========================================

[Binary Classification] (Threshold >= 5)
Accuracy:  0.82
Precision: 0.85 (When VLM says 'Relevant', is it?)
Recall:    0.90 (Did VLM find all relevant images?)
F1-Score:  0.87

[Score Accuracy] (Mean Absolute Error)
Page Score MAE:    1.23 (Avg distance from truth)
Context Score MAE: 1.45

[Correlation] (Do scores move in parallel?)
Pearson Correlation: 0.78 (1.0 = Perfect Alignment)

[Confidence Check]
Avg Error when Confidence is High (8-10): 0.95
Avg Error when Confidence is Low  (<5):   2.10
>> SUCCESS: Model is more accurate when confident.
```

### Interpreting Results

| Metric | Good Value | What It Means |
|--------|-----------|---------------|
| F1-Score | > 0.75 | Scanner and Auditor agree on what is relevant |
| Pearson Correlation | > 0.70 | Scores move in the same direction (system is stable) |
| MAE | < 2.0 | Score predictions are close to Judge's assessment |
| High Confidence Error < Low Confidence Error | Yes | Model knows when it is uncertain (well-calibrated) |

High divergence between Scanner and Auditor on specific images indicates potential greenwashing -- the image "looks relevant" to the optimistic Scanner but fails the Auditor's stricter evidence test.

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Context Source: FALLBACK" | The `.parquet` file was not found. The Judge is using the Scanner's summary instead of real page text. Provide the Parquet directory for stronger independence. |
| Low correlation despite correct setup | Check that both Scanner and Auditor are using the same `llava` model version |
| Slow processing | Each image requires a separate LLaVA inference call. Reduce batch size or use `--limit` in CLI mode |
