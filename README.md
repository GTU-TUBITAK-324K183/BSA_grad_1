# Greenwashing Detection Pipeline for Corporate Sustainability Reports

A modular, AI-powered system that analyzes corporate integrated/sustainability reports (PDFs) to detect potential **greenwashing** through visual and textual evidence analysis.

The pipeline processes raw PDF reports end-to-end: from parsing and data normalization, through AI-driven image-text relevance scoring, to independent auditor verification with quantitative metrics.

## Motivation

Corporate sustainability reports increasingly rely on imagery to convey environmental and social responsibility. However, the use of generic stock photography (e.g., handshakes, seedlings, globes) alongside substantive claims can constitute **greenwashing** -- creating a misleading impression of genuine sustainability efforts.

This project builds a multi-stage detection system that:
- Extracts and structures all content from PDF reports
- Uses Vision-Language Models (VLMs) to score image relevance against surrounding text
- Independently verifies findings with a separate "Judge" model to measure system reliability
- Produces quantitative metrics (F1-Score, Pearson Correlation, MAE) for evaluation

## Architecture Overview

The system follows a 4-stage pipeline architecture, where each stage is an independent module with its own interface:

```
PDF Reports
    |
    v
[Stage 1] MinerU Parser ──────────────> Structured JSON + Images
    |
    v
[Stage 2] Parquet Normalizer ─────────> Normalized Parquet Files
    |                                    (Blocks + Relations)
    v
[Stage 3] Greenwashing Scanner ───────> Detection Reports (JSON)
    |        (The "Detective")            Relevance Scores per Image
    v
[Stage 4] Independent Auditor ────────> Ground Truth + Metrics
             (The "Judge")                (F1, Accuracy, Correlation)
```

| Stage | Module | Role | Key Technology |
|-------|--------|------|----------------|
| 1 | [MinerU Parser](PRODUCT_1_MinerU_Parser/) | PDF ingestion and content extraction | MinerU/Magic-PDF, PySide6, Gradio |
| 2 | [Parquet Normalizer](PRODUCT_2_Parquet%20Normalization-Viewing/) | Data normalization into analysis-ready format | PyMuPDF, pandas, PyArrow |
| 3 | [Scanner Pipeline](PRODUCT_3_Scanner_Pipeline/) | High-recall greenwashing evidence detection | LLaVA via Ollama, ThreadPoolExecutor |
| 4 | [Independent Auditor](PRODUCT_4_Independent_Auditor/) | High-precision verification and metrics | LLaVA via Ollama, scikit-learn |

## Key Design Decisions

- **Detective vs. Judge Pattern**: Stage 3 (Scanner) is intentionally **optimistic** (high recall), using a 3-page sliding context window to cast a wide net. Stage 4 (Auditor) is **skeptical** (high precision), operating on single-page context to reduce hallucination bias. Comparing both outputs reveals greenwashing signals.
- **The "Data Exception" Rubric**: Both the Scanner and Auditor follow a shared rubric that distinguishes generic stock photos (penalized) from data-rich visuals like charts, maps, and branded photos (rewarded), even when they look visually simple.
- **Self-Contained Parquet Files**: Image binary data is embedded directly in Parquet files, making them portable and suitable for downstream ML training (e.g., CLIP baselines) without external file dependencies.
- **Ollama for Local Inference**: All VLM calls go through Ollama, keeping everything local and reproducible without cloud API costs.

## Quick Start

### Prerequisites

- **Python** 3.10+
- **Ollama** installed and running locally (`ollama serve`) with the `llava` model pulled
- GPU recommended for Stage 1 (MinerU) and Stages 3-4 (LLaVA inference)

### Installation

Each stage has its own `requirements.txt`. Install them as needed:

```bash
# Stage 1 - PDF Parser
pip install -r PRODUCT_1_MinerU_Parser/requirements.txt

# Stage 2 - Normalizer
pip install -r "PRODUCT_2_Parquet Normalization-Viewing/requirements.txt"

# Stage 3 - Scanner Pipeline
pip install -r PRODUCT_3_Scanner_Pipeline/requirements.txt

# Stage 4 - Independent Auditor
pip install -r PRODUCT_4_Independent_Auditor/requirements.txt
```

### Running the Pipeline

```bash
# 1. Parse PDFs into structured format
cd PRODUCT_1_MinerU_Parser && python main.py

# 2. Normalize parsed output into Parquet
cd "PRODUCT_2_Parquet Normalization-Viewing"
python -c "from report_normalization import normalize_report_batch; normalize_report_batch('input_dir', 'output_dir')"

# 3. Run the greenwashing scanner
cd PRODUCT_3_Scanner_Pipeline && python main.py

# 4. Run independent evaluation
cd PRODUCT_4_Independent_Auditor && python main.py
```

Each stage provides a GUI application. See individual module READMEs for detailed usage.

## Output Interpretation

The final output for each report includes:

- **Per-image relevance scores** (0-10) from both the Scanner and Auditor
- **Binary classification**: Relevant (score >= 5) vs. Not Relevant
- **Greenwashing risk score** (0.0 - 1.0) with reasoning
- **Evaluation metrics**: Accuracy, Precision, Recall, F1-Score, MAE, Pearson Correlation
- **Divergence analysis**: Where Scanner and Auditor disagree signals potential greenwashing (the image "looks good" but lacks substance)

## Project Structure

```
.
├── README.md                                   # This file
├── PRODUCT_1_MinerU_Parser/                    # Stage 1: PDF Parsing
│   ├── main.py                                 #   Qt GUI entry point
│   ├── src/
│   │   ├── parse_pdfs.py                       #   Core MinerU processing logic
│   │   ├── mineru_qt_app.py                    #   Desktop GUI (PySide6)
│   │   └── mineru_gradio_app.py                #   Web GUI (Gradio)
│   └── requirements.txt
├── PRODUCT_2_Parquet Normalization-Viewing/     # Stage 2: Data Normalization
│   ├── report_normalization/
│   │   ├── normalizer.py                       #   Blocks/Relations table generation
│   │   └── pdf_processor.py                    #   PyMuPDF-based extraction
│   ├── DATA_SCHEMA.md                          #   Parquet schema documentation
│   └── requirements.txt
├── PRODUCT_3_Scanner_Pipeline/                 # Stage 3: Greenwashing Scanner
│   ├── main.py                                 #   Tkinter GUI entry point
│   ├── src/
│   │   ├── pipeline.py                         #   Batch processing orchestrator
│   │   ├── image_analyzer.py                   #   LLaVA prompt + scoring logic
│   │   ├── layout_analyzer.py                  #   Prominence + intent heuristics
│   │   ├── data_loader.py                      #   Parquet reader (ReportBlock)
│   │   ├── toc_extractor.py                    #   Table of Contents detection
│   │   └── greenwashing_detector.py            #   Risk aggregation via LLM
│   └── requirements.txt
├── PRODUCT_4_Independent_Auditor/              # Stage 4: Verification & Metrics
│   ├── main.py                                 #   Tkinter GUI entry point
│   ├── src/
│   │   └── evaluator.py                        #   Judge prompt + sklearn metrics
│   ├── sanity_check_samples.py                 #   Manual inspection utility
│   └── requirements.txt
└── .gitignore
```

## Technologies Used

| Category | Technology |
|----------|-----------|
| PDF Parsing | MinerU (Magic-PDF), PyMuPDF |
| Data Format | Apache Parquet, pandas, PyArrow |
| Vision-Language Model | LLaVA (via Ollama) |
| Text Reasoning LLM | Llama 3 (via Ollama) |
| Desktop GUIs | PySide6 (Qt), Tkinter |
| Web Interface | Gradio |
| ML Metrics | scikit-learn, NumPy |
| Image Processing | Pillow |

## Team

Graduation Project -- v1

## License

This project was developed as an academic graduation project.