import gradio as gr
import os
from . import parse_pdfs
import asyncio
import threading

def process_batch(input_dir, output_dir, max_workers, progress=gr.Progress()):
    """
    Wrapper to run the batch processing with Gradio progress tracking.
    """
    if not input_dir:
        input_dir = "./input_pdfs"
    if not output_dir:
        output_dir = "./output_parsed"
        
    # Ensure paths are absolute or correct relative to CWD
    input_dir = os.path.abspath(input_dir)
    output_dir = os.path.abspath(output_dir)
    
    logs = []
    logs.append(f"🚀 Starting processing...")
    logs.append(f"📂 Input: {input_dir}")
    logs.append(f"📂 Output: {output_dir}")
    yield "\n".join(logs)
    
    # Run the async main in a new event loop
    try:
        # We can't easily hook into the deep async progress of RAGAnything from here without modifying it more,
        # but we can at least run it and report success/failure.
        # To make it "streaming", we'd need to capture stdout/stderr.
        
        # Simplified execution:
        asyncio.run(parse_pdfs.main(input_dir, output_dir, int(max_workers)))
        
        logs.append("✅ Processing Complete!")
        logs.append(f"Check results in: {output_dir}")
        yield "\n".join(logs)
        
    except Exception as e:
        logs.append(f"❌ Error: {str(e)}")
        yield "\n".join(logs)

# --- Gradio Interface ---

with gr.Blocks(title="MinerU Batch Processor") as app:
    gr.Markdown("# ⛏️ MinerU Batch PDF Parser")
    gr.Markdown("Process all PDFs in a folder using MinerU (Magic-PDF).")
    
    with gr.Row():
        input_path = gr.Textbox(
            label="Input Directory", 
            value=os.path.abspath("./input_pdfs"),
            placeholder="/path/to/input_pdfs"
        )
        output_path = gr.Textbox(
            label="Output Directory", 
            value=os.path.abspath("./output_parsed"),
            placeholder="/path/to/output_parsed"
        )
    
    with gr.Row():
        workers = gr.Slider(minimum=1, maximum=16, value=4, step=1, label="Max Workers")
    
    start_btn = gr.Button("🚀 Start Processing", variant="primary")
    
    log_output = gr.Textbox(label="Process Logs", lines=10, interactive=False)
    
    start_btn.click(
        fn=process_batch,
        inputs=[input_path, output_path, workers],
        outputs=[log_output]
    )

if __name__ == "__main__":
    app.queue().launch(inbrowser=True)
