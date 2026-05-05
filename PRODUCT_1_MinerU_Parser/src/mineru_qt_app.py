import sys
import os
import asyncio
import multiprocessing
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                               QLabel, QLineEdit, QPushButton, QProgressBar, QTextEdit, 
                               QFileDialog, QSpinBox, QGroupBox)
from PySide6.QtCore import Qt, QThread, Signal, QObject
from . import parse_pdfs

class WorkerSignals(QObject):
    """Signals for the worker thread"""
    progress = Signal(str)      # Log message
    finished = Signal()
    error = Signal(str)

class ParserWorker(QThread):
    """
    Worker thread to run the async parser logic without blocking the UI.
    """
    def __init__(self, input_dir, output_dir, max_workers, signals):
        super().__init__()
        self.input_dir = input_dir
        self.output_dir = output_dir
        self.max_workers = max_workers
        self.signals = signals

    def run(self):
        try:
            # We need to capture stdout/stderr to stream logs to GUI
            # But simpler here: manually emit signals for start/end 
            # and hopefully patch print or just rely on result.
            
            # Helper to redirect print to our signal
            class SignalRedirector:
                def __init__(self, signal):
                    self.signal = signal
                    # IMPORTANT: Mimic standard file object attributes
                    self.encoding = 'utf-8' 
                    self.errors = 'replace'
                    
                def write(self, text):
                    if text.strip():
                        self.signal.emit(text.strip())
                
                def flush(self): pass
                
                def isatty(self): return False

                def fileno(self): return 1 # Some libs check this, return stdout fd

                def close(self): pass

            # Backup stdio
            original_stdout = sys.stdout
            original_stderr = sys.stderr
            
            # Redirect
            sys.stdout = SignalRedirector(self.signals.progress)
            sys.stderr = SignalRedirector(self.signals.progress)

            self.signals.progress.emit(f"🚀 Starting processing...")
            self.signals.progress.emit(f"📂 Input: {self.input_dir}")
            self.signals.progress.emit(f"📂 Output: {self.output_dir}")

            # Run async code
            asyncio.run(parse_pdfs.main(self.input_dir, self.output_dir, self.max_workers))

            self.signals.progress.emit("✅ Processing Complete!")
            
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            self.signals.error.emit(f"{str(e)}\n\n{tb}")
        finally:
            # Restore stdio
            sys.stdout = original_stdout
            sys.stderr = original_stderr
            self.signals.finished.emit()

class MinerUApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MinerU PDF Parser")
        self.resize(700, 600)
        
        # Central Widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # Title
        title = QLabel("⛏️ MinerU Batch Processor")
        title.setStyleSheet("font-size: 24px; font-weight: bold; color: #333;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # --- Input Section ---
        input_group = QGroupBox("Input Directory")
        input_layout = QHBoxLayout()
        self.input_path = QLineEdit(os.path.abspath("./input_pdfs"))
        self.input_btn = QPushButton("Browse")
        self.input_btn.clicked.connect(self.browse_input)
        input_layout.addWidget(self.input_path)
        input_layout.addWidget(self.input_btn)
        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # --- Output Section ---
        output_group = QGroupBox("Output Directory")
        output_layout = QHBoxLayout()
        self.output_path = QLineEdit(os.path.abspath("./output_parsed"))
        self.output_btn = QPushButton("Browse")
        self.output_btn.clicked.connect(self.browse_output)
        output_layout.addWidget(self.output_path)
        output_layout.addWidget(self.output_btn)
        output_group.setLayout(output_layout)
        layout.addWidget(output_group)

        # --- Options ---
        options_layout = QHBoxLayout()
        
        self.workers_label = QLabel("Max Workers:")
        self.workers_spin = QSpinBox()
        self.workers_spin.setRange(1, 16)
        self.workers_spin.setValue(4)
        
        options_layout.addWidget(self.workers_label)
        options_layout.addWidget(self.workers_spin)
        options_layout.addStretch()
        layout.addLayout(options_layout)

        # --- Actions ---
        self.start_btn = QPushButton("Start Processing 🚀")
        self.start_btn.setMinimumHeight(45)
        self.start_btn.setStyleSheet("""
            QPushButton {
                background-color: #007AFF; 
                color: white; 
                font-size: 16px; 
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #0062CC;
            }
            QPushButton:disabled {
                background-color: #CCC;
            }
        """)
        self.start_btn.clicked.connect(self.start_processing)
        layout.addWidget(self.start_btn)

        # --- Progress & Logs ---
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 0) # Indeterminate
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        self.console_log = QTextEdit()
        self.console_log.setReadOnly(True)
        self.console_log.setStyleSheet("background-color: #1E1E1E; color: #00FF00; font-family: monospace;")
        layout.addWidget(self.console_log)

    def browse_input(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Input Directory")
        if dir_path:
            self.input_path.setText(dir_path)

    def browse_output(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if dir_path:
            self.output_path.setText(dir_path)

    def start_processing(self):
        input_dir = self.input_path.text()
        output_dir = self.output_path.text()
        workers = self.workers_spin.value()

        # Disable UI
        self.start_btn.setEnabled(False)
        self.progress_bar.show()
        self.console_log.clear()

        # Setup Thread
        self.signals = WorkerSignals()
        self.signals.progress.connect(self.log_message)
        self.signals.finished.connect(self.on_finished)
        self.signals.error.connect(self.on_error)

        self.worker = ParserWorker(input_dir, output_dir, workers, self.signals)
        self.worker.start()

    def log_message(self, msg):
        self.console_log.append(msg)
        # Auto scroll
        sb = self.console_log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def on_finished(self):
        self.start_btn.setEnabled(True)
        self.progress_bar.hide()
        self.log_message("\n--- Task Finished ---")

    def on_error(self, err_msg):
        self.log_message(f"\n❌ CRITICAL ERROR: {err_msg}")
        self.on_finished()

def main():
    multiprocessing.freeze_support() # Crucial for Windows PyInstaller apps using multiprocessing
    app = QApplication(sys.argv)
    
    # Set nice font if possible
    font = app.font()
    font.setPointSize(13)
    app.setFont(font)
    
    window = MinerUApp()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
