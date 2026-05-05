import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext
import threading
import sys
import os
from . import parse_pdfs  # Import the refactored script

class MinerUGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("MinerU PDF Parser GUI")
        self.root.geometry("600x500")
        
        # Style
        style = ttk.Style()
        style.theme_use('clam')
        
        # --- Variables ---
        self.input_dir_var = tk.StringVar(value=os.path.abspath("./input_pdfs"))
        self.output_dir_var = tk.StringVar(value=os.path.abspath("./output_parsed"))
        self.max_workers_var = tk.IntVar(value=4)
        self.is_running = False

        # --- Layout ---
        main_frame = ttk.Frame(root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Input Directory
        ttk.Label(main_frame, text="Input Directory (PDFs):").pack(anchor=tk.W, pady=(0, 5))
        input_frame = ttk.Frame(main_frame)
        input_frame.pack(fill=tk.X, pady=(0, 10))
        ttk.Entry(input_frame, textvariable=self.input_dir_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(input_frame, text="Browse", command=self.browse_input).pack(side=tk.LEFT)

        # Output Directory
        ttk.Label(main_frame, text="Output Directory:").pack(anchor=tk.W, pady=(0, 5))
        output_frame = ttk.Frame(main_frame)
        output_frame.pack(fill=tk.X, pady=(0, 10))
        ttk.Entry(output_frame, textvariable=self.output_dir_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(output_frame, text="Browse", command=self.browse_output).pack(side=tk.LEFT)

        # Options
        options_frame = ttk.LabelFrame(main_frame, text="Options", padding="10")
        options_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(options_frame, text="Max Workers:").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Spinbox(options_frame, from_=1, to=16, textvariable=self.max_workers_var, width=5).pack(side=tk.LEFT)
        
        # Buttons
        self.start_btn = ttk.Button(main_frame, text="Start Processing", command=self.start_processing)
        self.start_btn.pack(pady=10)
        
        # Progress Bar
        self.progress = ttk.Progressbar(main_frame, mode='indeterminate')
        self.progress.pack(fill=tk.X, pady=(0, 10))
        
        # Log Window
        ttk.Label(main_frame, text="Logs:").pack(anchor=tk.W)
        self.log_area = scrolledtext.ScrolledText(main_frame, height=10, state='disabled')
        self.log_area.pack(fill=tk.BOTH, expand=True)

        # Redirect stdout/stderr
        sys.stdout = TextRedirector(self.log_area, "stdout")
        sys.stderr = TextRedirector(self.log_area, "stderr")

    def browse_input(self):
        directory = filedialog.askdirectory()
        if directory:
            self.input_dir_var.set(directory)

    def browse_output(self):
        directory = filedialog.askdirectory()
        if directory:
            self.output_dir_var.set(directory)

    def start_processing(self):
        if self.is_running:
            return
        
        self.is_running = True
        self.start_btn.config(state='disabled')
        self.progress.start(10)
        self.log("🚀 Starting GUI process...", "stdout")
        
        input_dir = self.input_dir_var.get()
        output_dir = self.output_dir_var.get()
        workers = self.max_workers_var.get()

        # Run in thread
        threading.Thread(target=self.run_logic, args=(input_dir, output_dir, workers), daemon=True).start()

    def run_logic(self, input_dir, output_dir, workers):
        try:
            # We call the run_gui_interface from parse_pdfs which runs the async loop
            parse_pdfs.run_gui_interface(input_dir, output_dir, workers)
        except Exception as e:
            print(f"❌ GUI Error: {e}")
        finally:
            self.root.after(0, self.on_complete)

    def on_complete(self):
        self.is_running = False
        self.progress.stop()
        self.start_btn.config(state='normal')
        self.log("✅ Operation Finished.", "stdout")

    def log(self, message, source):
        # Thread safe logging
        self.root.after(0, lambda: self._write_log(message + "\n", source))

    def _write_log(self, message, source):
        self.log_area.config(state='normal')
        self.log_area.insert(tk.END, message, (source,))
        self.log_area.see(tk.END)
        self.log_area.config(state='disabled')

class TextRedirector:
    def __init__(self, widget, tag="stdout"):
        self.widget = widget
        self.tag = tag

    def write(self, str):
        self.widget.config(state='normal')
        self.widget.insert(tk.END, str, (self.tag,))
        self.widget.see(tk.END)
        self.widget.config(state='disabled')
    
    def flush(self):
        pass

def main():
    root = tk.Tk()
    app = MinerUGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
