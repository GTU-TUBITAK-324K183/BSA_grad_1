#!/usr/bin/env python3
"""
Greenwashing Evaluator GUI
"""
import os
import sys
import json
import threading
import subprocess
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from src.evaluator import generate_ground_truth_template, evaluate

class IORedirector:
    """A helper class to redirect stdout/stderr to a text widget."""
    def __init__(self, text_widget, root):
        self.text_widget = text_widget
        self.root = root

    def write(self, str):
        self.root.after(0, self._append_text, str)

    def flush(self):
        pass

    def _append_text(self, str):
        self.text_widget.configure(state=tk.NORMAL)
        self.text_widget.insert(tk.END, str)
        self.text_widget.see(tk.END)
        self.text_widget.configure(state=tk.DISABLED)

class EvaluatorGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Greenwashing Pipeline - Step 4: LLM Judge Evaluator")
        self.root.geometry("900x700")
        
        self.ollama_process = None
        self._setup_bundled_ollama()
        
        # Main Frame
        main_frame = ttk.Frame(root, padding="10")
        main_frame.pack(expand=True, fill='both')
        
        # Header
        ttk.Label(main_frame, text="Step 4: Batch Evaluation", font=("Helvetica", 16, "bold")).pack(anchor='w', pady=(0, 10))
        ttk.Label(main_frame, text="Select the folder containing Pipeline Outputs to Evaluate.").pack(anchor='w', pady=(0, 20))
        
        # Inputs Frame
        input_frame = ttk.LabelFrame(main_frame, text="Input Directories", padding="10")
        input_frame.pack(fill='x', pady=5)
        
        # Source Directory
        ttk.Label(input_frame, text="Pipeline Outputs Directory (JSONs):").pack(anchor='w', pady=2)
        self.batch_dir_path = tk.StringVar()
        entry_frame = ttk.Frame(input_frame)
        entry_frame.pack(fill='x', pady=5)
        ttk.Entry(entry_frame, textvariable=self.batch_dir_path).pack(side='left', fill='x', expand=True)
        ttk.Button(entry_frame, text="Browse Dir", command=lambda: self.browse_dir(self.batch_dir_path)).pack(side='right', padx=(5, 0))

        # Parquet Directory
        ttk.Label(input_frame, text="Parquet Directory (Optional, for fresh Image lookup):").pack(anchor='w', pady=2)
        self.batch_parquet_path = tk.StringVar()
        entry_frame2 = ttk.Frame(input_frame)
        entry_frame2.pack(fill='x', pady=5)
        ttk.Entry(entry_frame2, textvariable=self.batch_parquet_path).pack(side='left', fill='x', expand=True)
        ttk.Button(entry_frame2, text="Browse Dir", command=lambda: self.browse_dir(self.batch_parquet_path)).pack(side='right', padx=(5, 0))

        # Action Area
        action_frame = ttk.Frame(main_frame, padding="20")
        action_frame.pack(fill='x')
        
        ttk.Button(action_frame, text="▶ Run Batch Evaluation", command=self.run_batch, width=30).pack(pady=10)
        
        # Log area at bottom
        log_frame = ttk.LabelFrame(root, text="Processing Logs", padding="5")
        log_frame.pack(side='bottom', fill='both', expand=True, padx=10, pady=10)
        self.log_text = scrolledtext.ScrolledText(log_frame, height=15, state=tk.DISABLED)
        self.log_text.pack(fill='both', expand=True)
        
        # Redirect stdout
        sys.stdout = IORedirector(self.log_text, root)
        sys.stderr = IORedirector(self.log_text, root)
        
        print("Evaluator Ready.")
        self._check_ollama_status()

    def _setup_bundled_ollama(self):
        """Start bundled Ollama if available (Copied from gui_app.py logic)"""
        if getattr(sys, 'frozen', False):
             # Try _internal/ollama first (PyInstaller default)
             internal_dir = os.path.join(sys._MEIPASS, "ollama")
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
            print(f"No bundled Ollama found at {ollama_exe}, assuming external server at localhost:11434.")
            self.ollama_host = "http://localhost:11434"

    def _monitor_ollama_output(self, pipe, prefix):
        """Read output from process pipe and log it."""
        for line in iter(pipe.readline, b''):
            try:
                line_str = line.decode('utf-8', errors='replace').strip()
                if line_str:
                    print(f"[{prefix}] {line_str}")
            except Exception:
                pass

        threading.Thread(target=check, daemon=True).start()

    def _check_ollama_status(self):
        def check():
            url = f"{self.ollama_host}/api/tags"
            for i in range(20): # Retry long enough for model loading
                try:
                    import requests
                    resp = requests.get(url, timeout=2)
                    if resp.status_code == 200:
                        models = resp.json().get("models", [])
                        model_names = [m["name"] for m in models]
                        print(f"✓ Ollama connected at {url}")
                        print(f"  Loaded Models: {', '.join(model_names)}")
                        
                        if not any("llava" in m for m in model_names):
                            print("⚠ WARNING: 'llava' model not found! Batch generation will fail (404).")
                            print("  Ensure you copied the 'models' folder correctly.")
                        return
                except:
                    if i % 2 == 0: print(f"Waiting for Ollama ({i})...")
                    time.sleep(1)
            print(f"Could not connect to Ollama at {url}")
            
        threading.Thread(target=check, daemon=True).start()

    def browse_dir(self, var):
        d = filedialog.askdirectory()
        if d:
            var.set(d)

    def run_batch(self):
        folder = self.batch_dir_path.get()
        parquet_folder = self.batch_parquet_path.get()
        
        if not folder:
            messagebox.showerror("Error", "Please select Report Directory")
            return
            
        def worker():
            import glob
            # Pattern change: *_report.json
            files = glob.glob(os.path.join(folder, "*_report.json"))
            if not files:
                print("No *_report.json files found in directory.")
                return
            
            print(f"Found {len(files)} reports to process.")
            
            agg_stats = {
                "accuracy": [], "precision": [], "recall": [], "f1": [], "mae_page": []
            }
            
            for i, report_file in enumerate(files):
                base_name = os.path.basename(report_file)
                # reportname_report.json -> reportname
                report_name_core = base_name.replace("_report.json", "")
                
                print(f"\n[{i+1}/{len(files)}] Processing {base_name}...")
                
                # 1. Generate/Check Ground Truth
                # Name: reportname_ground_truth.json
                gt_file = os.path.join(folder, f"{report_name_core}_ground_truth.json")
                
                if not os.path.exists(gt_file):
                    print("   - generating ground truth (using LLM)...")
                    # Try to find parquet
                    # Name: reportname_normalized_blocks.parquet
                    pq_file = None
                    if parquet_folder:
                        potential_pq = os.path.join(parquet_folder, f"{report_name_core}_normalized_blocks.parquet")
                        if os.path.exists(potential_pq):
                            pq_file = potential_pq
                        else:
                             print(f"   - parquet not found: {potential_pq}")
                    
                    try:
                        generate_ground_truth_template(report_file, gt_file, auto_label=True, parquet_path=pq_file)
                    except Exception as e:
                        print(f"   - FAILED to generate GT: {e}")
                        continue
                
                # 2. Evaluate
                try:
                    res = evaluate(report_file, gt_file)
                    for k in agg_stats:
                        if k in res:
                            agg_stats[k].append(res[k])
                except Exception as e:
                    print(f"   - Evaluation failed: {e}")

            # Final Stats
            print("\n" + "="*50)
            print("BATCH EVALUATION COMPLETE")
            print("="*50)
            if agg_stats["accuracy"]:
                print(f"Processed: {len(agg_stats['accuracy'])} reports.")
                print(f"Average Accuracy:  {sum(agg_stats['accuracy'])/len(agg_stats['accuracy']):.4f}")
                print(f"Average Precision: {sum(agg_stats['precision'])/len(agg_stats['precision']):.4f}")
                print(f"Average Recall:    {sum(agg_stats['recall'])/len(agg_stats['recall']):.4f}")
                print(f"Average F1 Score:  {sum(agg_stats['f1'])/len(agg_stats['f1']):.4f}")
                print(f"Average MAE (Page):{sum(agg_stats['mae_page'])/len(agg_stats['mae_page']):.4f}")
            else:
                print("No valid results collected.")

        threading.Thread(target=worker).start()

if __name__ == "__main__":
    root = tk.Tk()
    app = EvaluatorGUI(root)
    root.mainloop()
