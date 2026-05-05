# Stage 1 -- MinerU PDF Parser

**Role in Pipeline**: First stage -- ingests raw corporate sustainability report PDFs and extracts structured content (text blocks, images, tables) using MinerU/Magic-PDF with GPU acceleration.

## What It Does

Takes a folder of PDF reports and produces a structured output directory for each, containing:
- `content_list.json` -- ordered list of all content blocks with bounding boxes and page indices
- `middle.json` -- document metadata
- `images/` -- extracted images with unique filenames

This output format is consumed directly by [Stage 2 (Parquet Normalizer)](../PRODUCT_2_Parquet%20Normalization-Viewing/).

## Interfaces

The module provides two interfaces:

| Interface | Technology | Launch Command |
|-----------|-----------|----------------|
| Desktop GUI | PySide6 (Qt) | `python main.py` |
| Web Interface | Gradio | `python -m src.mineru_gradio_app` |

Both interfaces support:
- Selecting input/output directories
- Configuring parallelism (max workers)
- Real-time logging and progress tracking

## Project Structure

```
PRODUCT_1_MinerU_Parser/
├── main.py                     # Entry point -- launches the Qt desktop GUI
├── src/
│   ├── parse_pdfs.py           # Core processing logic (invokes MinerU CLI internally)
│   ├── mineru_qt_app.py        # PySide6 desktop application with threaded worker
│   ├── mineru_gradio_app.py    # Gradio web interface
│   ├── mineru_gui.py           # Legacy Tkinter GUI (deprecated)
│   └── __init__.py
├── input_pdfs/                 # Default input directory (place PDFs here)
├── output_parsed/              # Default output directory
├── patch_files.py              # Patches for known library issues in venv
├── packaging_guide.md          # Instructions for building a Windows .exe
└── requirements.txt
```

## Prerequisites

- Python 3.9+
- [MinerU](https://github.com/opendatalab/MinerU) installed and configured with model weights (see their docs for `magic-pdf.json` setup)
- GPU recommended for reasonable processing speed
- Visual Studio C++ Redistributables (Windows only)

## Installation

```bash
python -m venv venv
source venv/bin/activate   # Windows: .\venv\Scripts\activate

pip install -r requirements.txt
```

MinerU requires model weights to be downloaded separately. Follow the [official MinerU setup guide](https://github.com/opendatalab/MinerU) to configure `magic-pdf.json`.

## Usage

### Desktop GUI (Recommended)

```bash
python main.py
```

1. Set the **Input Directory** (folder containing PDFs)
2. Set the **Output Directory**
3. Adjust **Max Workers** (default: 4)
4. Click **Start Processing**

Logs stream in real time in the console panel. stdout/stderr from MinerU are redirected to the GUI via a threaded worker to keep the UI responsive.

### Web Interface

```bash
python -m src.mineru_gradio_app
```

Opens at `http://127.0.0.1:7860`. Same functionality as the desktop GUI but accessible from a browser.

## Output Format

For each processed PDF, MinerU creates:

```
output_parsed/
└── ReportName/
    └── auto/
        ├── ReportName_content_list.json    # Ordered content blocks
        ├── ReportName_middle.json          # Document metadata
        └── images/                         # Extracted images
            ├── abc123.jpg
            └── ...
```

Each entry in `content_list.json`:

```json
{
    "type": "text | image | table",
    "text": "extracted text content",
    "img_path": "images/abc123.jpg",
    "bbox": [x0, y0, x1, y1],
    "page_idx": 0
}
```

Bounding boxes are normalized to a 0--1000 scale.

## Packaging (Windows EXE)

See [packaging_guide.md](packaging_guide.md) for detailed PyInstaller instructions, including size optimization tips.

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Model load errors | Verify `magic-pdf.json` points to the correct model weight paths |
| Missing imports at runtime | Run via `python main.py` (sets up `sys.path` automatically) |
| Library-specific errors | Run `python patch_files.py` to apply known patches |
