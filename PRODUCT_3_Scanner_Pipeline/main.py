#!/usr/bin/env python3
"""
Greenwashing Detection Pipeline - Batch Processing GUI
A Tkinter-based GUI for processing parquet-formatted corporate reports.
"""
import os
import sys
import json
import threading
import subprocess
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
import requests

# Add src to path for imports
if getattr(sys, 'frozen', False):
    # Running as compiled exe
    base_path = sys._MEIPASS
else:
    # Running as script
    base_path = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, base_path)

from src.pipeline import GreenwashingPipeline



class IORedirector:
    """A helper class to redirect stdout/stderr to a text widget."""
    def __init__(self, text_widget, root):
        self.text_widget = text_widget
        self.root = root
        self.buffer = ""

    def write(self, str):
        self.root.after(0, self._append_text, str)

    def flush(self):
        pass

    def _append_text(self, str):
        self.text_widget.configure(state=tk.NORMAL)
        self.text_widget.insert(tk.END, str)
        self.text_widget.see(tk.END)
        self.text_widget.configure(state=tk.DISABLED)


class PipelineGUI:

    def __init__(self, root):
        self.root = root
        self.root.title("Greenwashing Detection Pipeline")
        self.root.geometry("800x600")
        self.root.minsize(600, 400)
        
        # State
        self.selected_files = []
        self.company_summaries = {}
        self.ollama_host = "http://localhost:11434"
        self.is_processing = False
        self.stop_requested = False
        self.ollama_process = None
        
        self._setup_bundled_ollama()
        self._create_widgets()
        self._check_ollama_status()
        
        # Register cleanup
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Redirect stdout/stderr to log
        if sys.stdout is None or getattr(sys, 'frozen', False):
            sys.stdout = IORedirector(self.log_text, self.root)
        if sys.stderr is None or getattr(sys, 'frozen', False):
            sys.stderr = IORedirector(self.log_text, self.root)

    def _setup_bundled_ollama(self):
        """Start bundled Ollama if available."""
        # ... (rest of method is fine, no changes needed here but context requires careful replacement)
        # Check for bundled ollama in _internal/ollama or similar
        # When frozen, we look in sys._MEIPASS or beside the exe
        if getattr(sys, 'frozen', False):
             # PyInstaller extract location
             internal_dir = os.path.join(sys._MEIPASS, "ollama")
             # OR beside the exe (if one-dir mode and not passing everything to temp)
             # usually with onedir, extraneous files are in the dist folder, 
             # but we'll try internal first if we bundled it as data.
             if not os.path.exists(internal_dir):
                 # Fallback to current directory (dist/GreenwashingPipeline/ollama)
                 internal_dir = os.path.join(os.path.dirname(sys.executable), "_internal", "ollama")
                 
             if not os.path.exists(internal_dir):
                 # One last check for simple structure
                 internal_dir = os.path.join(os.path.dirname(sys.executable), "ollama")
        else:
            # Dev mode
            internal_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_internal", "ollama")

        ollama_exe = os.path.join(internal_dir, "ollama.exe")
        
        if os.path.exists(ollama_exe):
            try:
                # Start Ollama server
                # We set OLLAMA_MODELS to the same directory if we want strict containment,
                # but usually Ollama expects models in ~/.ollama. 
                # To make it portable, we should set OLLAMA_MODELS env var.
                env = os.environ.copy()
                env["OLLAMA_MODELS"] = internal_dir
                
                # Avoiding port conflict with system-installed Ollama (11434)
                # We use a custom port for the bundled GPU-optimized instance.
                custom_port = "11499"
                custom_host = f"127.0.0.1:{custom_port}"
                
                env["OLLAMA_HOST"] = custom_host
                env["OLLAMA_ORIGINS"] = "*" # Allow all origins just in case
                
                # PERFORMANCE TUNING: Enable parallel requests for powerful GPUs
                env["OLLAMA_NUM_PARALLEL"] = "4" 
                env["OLLAMA_MAX_LOADED_MODELS"] = "1" # We only use one model at a time usually
                env["OLLAMA_DEBUG"] = "1" # Enable verbose logs for debugging speed

                
                # subprocess.CREATE_NO_WINDOW for windows to hide console
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                
                print(f"Starting bundled Ollama from {ollama_exe} on PORT {custom_port} with PARALLEL=4...")
                self.ollama_process = subprocess.Popen(
                    [ollama_exe, "serve"],
                    env=env,
                    startupinfo=startupinfo,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE
                )
                
                # Give it a moment to start
                time.sleep(2)
                self.ollama_host = f"http://{custom_host}"
                os.environ["OLLAMA_HOST"] = self.ollama_host

                # Start monitoring output
                threading.Thread(target=self._monitor_ollama_output, args=(self.ollama_process.stdout, "OLLAMA_OUT"), daemon=True).start()
                threading.Thread(target=self._monitor_ollama_output, args=(self.ollama_process.stderr, "OLLAMA_ERR"), daemon=True).start()

            except Exception as e:
                print(f"Failed to start bundled Ollama: {e}")
                # Fallback to default if custom fails, but unlikely
                self.ollama_host = "http://localhost:11434"
        else:
            print(f"No bundled Ollama found at {ollama_exe}, assuming external server.")

    def _monitor_ollama_output(self, pipe, prefix):
        """Read output from process pipe and log it."""
        for line in iter(pipe.readline, b''):
            try:
                line_str = line.decode('utf-8', errors='replace').strip()
                if line_str:
                    self._log(f"[{prefix}] {line_str}")
            except Exception:
                pass


    def _on_close(self):
        """Cleanup processes on exit."""
        if self.ollama_process:
            try:
                print("Stopping Ollama...")
                self.ollama_process.terminate()
                self.ollama_process.wait(timeout=3)
            except:
                if self.ollama_process:
                    self.ollama_process.kill()
        self.root.destroy()
    
    def _create_widgets(self):
        # Main container
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # --- Data Source Section ---
        source_frame = ttk.LabelFrame(main_frame, text="Data Source", padding="5")
        source_frame.pack(fill=tk.X, pady=(0, 10))
        
        btn_frame = ttk.Frame(source_frame)
        btn_frame.pack(fill=tk.X)
        
        ttk.Button(btn_frame, text="Select Folder", command=self._select_folder).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(btn_frame, text="Select Files", command=self._select_files).pack(side=tk.LEFT)
        
        self.source_label = ttk.Label(source_frame, text="No files selected", foreground="gray")
        self.source_label.pack(fill=tk.X, pady=(5, 0))
        
        # --- Company Summary Section ---
        summary_frame = ttk.LabelFrame(main_frame, text="Company Summary", padding="5")
        summary_frame.pack(fill=tk.X, pady=(0, 10))
        
        summary_btn_frame = ttk.Frame(summary_frame)
        summary_btn_frame.pack(fill=tk.X)
        
        ttk.Button(summary_btn_frame, text="Load JSON", command=self._load_summary).pack(side=tk.LEFT, padx=(0, 5))
        
        self.summary_label = ttk.Label(summary_frame, text="No summary loaded", foreground="gray")
        self.summary_label.pack(fill=tk.X, pady=(5, 0))
        
        # --- Ollama Section ---
        ollama_frame = ttk.LabelFrame(main_frame, text="Ollama Connection", padding="5")
        ollama_frame.pack(fill=tk.X, pady=(0, 10))
        
        ollama_row = ttk.Frame(ollama_frame)
        ollama_row.pack(fill=tk.X)
        
        ttk.Label(ollama_row, text="Host:").pack(side=tk.LEFT)
        self.ollama_entry = ttk.Entry(ollama_row, width=30)
        self.ollama_entry.insert(0, self.ollama_host)
        self.ollama_entry.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(ollama_row, text="Check Connection", command=self._check_ollama_status).pack(side=tk.LEFT)
        
        self.ollama_status = ttk.Label(ollama_frame, text="● Checking...", foreground="gray")
        self.ollama_status.pack(fill=tk.X, pady=(5, 0))
        
        # --- Control Section ---
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.start_btn = ttk.Button(control_frame, text="▶ Start Processing", command=self._start_processing)
        self.start_btn.pack(side=tk.LEFT, padx=(0, 5))
        
        self.stop_btn = ttk.Button(control_frame, text="■ Stop", command=self._stop_processing, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT)
        
        # Progress bar
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(control_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(10, 0))
        
        self.progress_label = ttk.Label(control_frame, text="0/0")
        self.progress_label.pack(side=tk.LEFT, padx=(5, 0))
        
        # --- Log Section ---
        log_frame = ttk.LabelFrame(main_frame, text="Log", padding="5")
        log_frame.pack(fill=tk.BOTH, expand=True)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, state=tk.DISABLED, wrap=tk.WORD)
        self.log_text.pack(fill=tk.BOTH, expand=True)
    
    def _log(self, message):
        """Add message to log window."""
        self.root.after(0, self._append_log, f"> {message}\n")

    def _append_log(self, text):
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, text)
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)
        
    def _select_folder(self):
        folder = filedialog.askdirectory(title="Select folder containing parquet files")
        if folder:
            files = list(Path(folder).glob("*_normalized_blocks.parquet"))
            if files:
                self.selected_files = [str(f) for f in files]
                self.source_label.config(text=f"{len(files)} files found in {Path(folder).name}", foreground="green")
                self._log(f"Loaded {len(files)} parquet files from {folder}")
                self._validate_companies()
            else:
                self.source_label.config(text="No parquet files found", foreground="red")
                self._log("No *_normalized_blocks.parquet files found in selected folder")


    def _select_files(self):
        files = filedialog.askopenfilenames(
            title="Select parquet files",
            filetypes=[("Parquet files", "*_normalized_blocks.parquet"), ("All files", "*.*")]
        )
        if files:
            self.selected_files = list(files)
            self.source_label.config(text=f"{len(files)} files selected", foreground="green")
            self._log(f"Selected {len(files)} parquet files")
            self._validate_companies()
    
    def _load_summary(self):
        file = filedialog.askopenfilename(
            title="Select company summary JSON",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if file:
            try:
                with open(file, 'r', encoding='utf-8') as f:
                    self.company_summaries = json.load(f)
                self.summary_label.config(
                    text=f"✓ Loaded {len(self.company_summaries)} companies from {Path(file).name}",
                    foreground="green"
                )
                self._log(f"Loaded {len(self.company_summaries)} company summaries")
                self._validate_companies()
            except Exception as e:
                self.summary_label.config(text=f"Error: {e}", foreground="red")
                self._log(f"Failed to load summary: {e}")
    
    def _extract_company_name(self, filename):
        """Extract company name from filename like 'CompanyName_IR_2024_normalized_blocks.parquet'"""
        basename = Path(filename).name
        # Pattern: {CompanyName}_IR_{Year}_normalized_blocks.parquet
        parts = basename.split("_IR_")
        if parts:
            return parts[0]
        return None
    
    def _validate_companies(self):
        """Check if all selected files have matching company summaries."""
        if not self.selected_files or not self.company_summaries:
            return
        
        missing = []
        for f in self.selected_files:
            company = self._extract_company_name(f)
            if company and company not in self.company_summaries:
                missing.append(company)
        
        if missing:
            unique_missing = list(set(missing))
            self._log(f"⚠ Warning: {len(unique_missing)} companies missing from summary: {', '.join(unique_missing[:5])}{'...' if len(unique_missing) > 5 else ''}")
    
    def _check_ollama_status(self):
        """Check if Ollama is running."""
        self.ollama_host = self.ollama_entry.get().strip()
        os.environ["OLLAMA_HOST"] = self.ollama_host
        
        def check():
            try:
                resp = requests.get(f"{self.ollama_host}/api/tags", timeout=5)
                if resp.status_code == 200:
                    models = resp.json().get("models", [])
                    model_names = [m.get("name", "?") for m in models]
                    self.root.after(0, lambda: self._update_ollama_status(True, model_names))
                else:
                    self.root.after(0, lambda: self._update_ollama_status(False, []))
            except Exception as e:
                self.root.after(0, lambda: self._update_ollama_status(False, [], str(e)))
        
        threading.Thread(target=check, daemon=True).start()
    
    def _update_ollama_status(self, connected, models, error=None):
        if connected:
            model_str = ", ".join(models[:3]) + ("..." if len(models) > 3 else "")
            self.ollama_status.config(text=f"● Connected ({model_str})", foreground="green")
        else:
            self.ollama_status.config(text=f"● Not connected: {error or 'Ollama not running'}", foreground="red")
    
    def _start_processing(self):
        if not self.selected_files:
            messagebox.showwarning("No Data", "Please select parquet files first.")
            return
        if not self.company_summaries:
            if not messagebox.askyesno("No Summary", "No company summary loaded. Continue anyway?"):
                return
        
        self.is_processing = True
        self.stop_requested = False
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        
        threading.Thread(target=self._process_batch, daemon=True).start()
    
    def _stop_processing(self):
        self.stop_requested = True
        self._log("Stop requested. Waiting for current report to finish...")
    
    def _process_batch(self):
        """Process all selected files."""
        # Determine data directory (assume all files are in same folder)
        data_dir = str(Path(self.selected_files[0]).parent)
        output_dir = os.path.join(os.path.dirname(data_dir), "results")
        os.makedirs(output_dir, exist_ok=True)
        
        pipeline = GreenwashingPipeline(data_dir=data_dir, output_dir=output_dir)
        
        total = len(self.selected_files)
        for i, filepath in enumerate(self.selected_files):
            if self.stop_requested:
                self._log("Processing stopped by user.")
                break
            
            # Extract report name
            basename = Path(filepath).name
            report_name = basename.replace("_normalized_blocks.parquet", "")
            company = self._extract_company_name(filepath)
            summary = self.company_summaries.get(company, "No summary available.")
            
            # Update progress
            self.root.after(0, lambda i=i, t=total: self._update_progress(i, t, report_name))
            
            try:
                self._log(f"Processing {report_name}...")
                pipeline.process_report(report_name, summary)
                self._log(f"✓ Completed {report_name}")
            except Exception as e:
                self._log(f"✗ Error processing {report_name}: {e}")
        
        # Done
        self.root.after(0, self._processing_complete)
    
    def _update_progress(self, current, total, report_name):
        pct = (current / total) * 100 if total > 0 else 0
        self.progress_var.set(pct)
        self.progress_label.config(text=f"{current}/{total}")
    
    def _processing_complete(self):
        self.is_processing = False
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.progress_var.set(100)
        self._log("=== Batch processing complete ===")
        messagebox.showinfo("Complete", "Batch processing finished. Results saved to 'results/' folder.")


def main():
    root = tk.Tk()
    app = PipelineGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()


