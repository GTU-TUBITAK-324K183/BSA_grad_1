# Packaging MinerU for Windows 📦

Since you are running this natively, you can use **PyInstaller** to bundle `mineru_qt_app.py` into a standalone `.exe` file.

## Prerequisites (On Windows)

1.  **Activate your Environment**:
    Make sure you are in the same environment where `mineru`, `lightrag`, and `PySide6` are installed.
    ```powershell
    # Example
    .\venv\Scripts\activate
    ```

2.  **Install PyInstaller**:
    ```powershell
    pip install pyinstaller
    ```

## Building the App

Run the following command in the `mineru_work` directory:

```powershell
pyinstaller --noconfirm --onedir --windowed --name "MinerU Parser" --add-data "parse_pdfs.py;." mineru_qt_app.py
```

### Explanation of Flags:
*   `--noconfirm`: Don't ask to overwrite existing build folders.
*   `--onedir`: Creates a directory containing the executable (faster startup than `--onefile`).
*   `--windowed`: Hides the console window (GUI mode).
*   `--name "MinerU Parser"`: Name of your .exe.
*   `--add-data "parse_pdfs.py;."`: Bundles the dependency script. (Note: On Windows use `;`, on Mac use `:`).

## Troubleshooting Common Issues

### 1. Missing `mineru` dependencies
MinerU loads many models dynamically. If the app opens and immediately closes, or errors about missing files:
You may need to collect all data files for `mineru` and `raganything`.

Try using a `.spec` file for more control (see below).

### 2. Antivirus
Sometimes un-signed `.exe` files from PyInstaller are flagged. You may need to add an exclusion.

## Advanced: Using a Spec File

If the simple command fails, save this as `mineru.spec` and run `pyinstaller mineru.spec`:

```python
# mineru.spec
# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['mineru_qt_app.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('parse_pdfs.py', '.'),
        # Add other config files or model folders if needed
        # ('./rag_storage', 'rag_storage'), 
    ],
    hiddenimports=[
        'raganything', 'lightrag', 'mineru', 'magic_pdf', 'PySide6'
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='MinerU Parser',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False, # Set True to invoke console for debugging
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='MinerU Parser',
)
```

## 📉 Reducing App Size (Optimization)

Your environment is large (~3.5GB) mostly due to **PySide6 (1.1GB)** and **Torch**. PyInstaller might try to bundle all of Qt (3D, WebEngine, etc.) even if you don't use it.

To significantly shrink your app, add `--exclude-module` flags to your command.

### Recommended Command for Minimizing Size:
```powershell
pyinstaller --noconfirm --onedir --windowed --name "MinerU Parser" `
    --add-data "parse_pdfs.py;." `
    --exclude-module PySide6.QtWebEngine `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.Qt3DInput `
    --exclude-module PySide6.Qt3DLogic `
    --exclude-module PySide6.Qt3DRender `
    --exclude-module PySide6.QtCharts `
    --exclude-module PySide6.QtDataVisualization `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtSql `
    --exclude-module PySide6.QtTest `
    --exclude-module tkinter `
    --exclude-module raganything `
    --exclude-module lightrag `
    mineru_qt_app.py
```
*Note: We optimized `parse_pdfs.py` to use the CLI directly, so we can also safely exclude `raganything` and `lightrag` to save even more space.*
```
