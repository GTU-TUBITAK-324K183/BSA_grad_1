import json
import os
import argparse
import pandas as pd
from typing import List, Dict, Any
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, mean_absolute_error
import numpy as np
import requests
import base64

def load_json(filepath: str) -> Dict:
    with open(filepath, 'r') as f:
        return json.load(f)

from io import BytesIO
from PIL import Image

def process_image_params(image_bytes: bytes) -> str:
    """Same resizing/formatting logic as Pipeline to ensure consistent vision."""
    try:
        image = Image.open(BytesIO(image_bytes))
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        max_dim = 1024
        if max(image.size) > max_dim:
            ratio = max_dim / max(image.size)
            new_size = (int(image.size[0] * ratio), int(image.size[1] * ratio))
            image = image.resize(new_size, Image.Resampling.LANCZOS)
        
        buffered = BytesIO()
        image.save(buffered, format="JPEG", quality=85)
        return base64.b64encode(buffered.getvalue()).decode('utf-8')
    except Exception as e:
        print(f"Warning: Image processing failed ({e}), using raw bytes.")
        return base64.b64encode(image_bytes).decode('utf-8')

def get_vlm_judge_score(image_data: str, page_text: str, context_text: str) -> Dict:
    """
    Uses the VLM (LLaVA) as a 'Judge' to independently assess relevance.
    """
    # DEBUG: Check context length
    if len(page_text) > 100 or len(context_text) > 100:
        # Only print once or twice to avoid spam, or print generic "Context Injected"
        pass 

    prompt = f"""
    You are an impartial, strict AI Auditor evaluating the quality of an integrated report.
    **YOUR GOAL**: Verify if the image is truly **RELEVANT** and **EVIDENTIARY**, or just **DECORATION**.

    TEXT ON PAGE (CRITICAL CONTEXT):
    {page_text[:1500]}...
    
    EXTENDED CONTEXT:
    {context_text[:1000]}...
    
    TASK:
    Rate the relevance of the image (0-10).

    **SCORING RUBRIC (MUST FOLLOW)**:
    1. **Generic Stock (Score 0-3)**: 
       - Random people shaking hands, seedlings, generic clouds/globes.
       - Images that could belong to ANY company.
    
    2. **The "Data Exception" (Score 7-10)**:
       - If the image contains **SPECIFIC NUMBERS, NAMES, DATES, or DATA** (e.g. charts, graphs, tables), it is RELEVANT.
       - Even if visually simple, DATA = EVIDENCE.
    
    3. **Evidentiary Photos (Score 8-10)**:
       - Real photos of the company's specific facilities, branded equipment, or identifiable employees.
    
    4. **Contextual Relevance**:
       - If the text explicitly references the image content (e.g. "Figure 3 shows our wind farm"), score HIGH.
    
    Output ONLY valid JSON:
    {{
        "judge_relevance_page": <int>,
        "judge_relevance_context": <int>,
        "judge_reasoning": "<string>"
    }}
    """
    
    try:
        base_url = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        response = requests.post(
            f"{base_url}/api/generate",
            json={
                "model": "llava",
                "prompt": prompt,
                "images": [image_data],
                "stream": False,
                "format": "json"
            }
        )
        return response.json().get("response", "{}")
    except Exception as e:
        print(f"Judge Error: {e}")
        return "{}"

def generate_ground_truth_template(report_path: str, output_path: str, auto_label: bool = False, parquet_path: str = None):
    """
    Generates a template JSON for Ground Truth.
    If auto_label is True, uses VLM as a Judge to generate scores.
    """
    report = load_json(report_path)
    images = report.get("image_details", [])
    
    # Load parquet if needed for image data (to send to Judge)
    image_map = {}
    if auto_label and parquet_path:
        try:
            print(f"Loading parquet from {parquet_path}...")
            df = pd.read_parquet(parquet_path)
            # Create a map of block_id -> image_bytes
            # AND page_idx -> text_content
            image_df = df[df['type'] == 'image']
            text_df = df[df['type'] == 'text']
            
            for _, row in image_df.iterrows():
                if row['image_data'] is not None:
                    image_map[row['block_id']] = row['image_data']
            
            # Group text by page
            text_map = {}
            if not text_df.empty:
                # Assuming 'page_idx' and 'content_text' columns exist
                for pid, group in text_df.groupby('page_idx'):
                    # Join all text blocks on the page
                    page_content = " ".join(group['content_text'].astype(str).tolist())
                    text_map[pid] = page_content
            
            print(f"Loaded {len(image_map)} images and text for {len(text_map)} pages from parquet.")
        except Exception as e:
            print(f"Failed to load parquet for auto-labeling: {e}")

    ground_truth = []
    print(f"Generating Ground Truth for {len(images)} images...")
    
    for i, img in enumerate(images):
        bid = img.get("block_id")
        
        # Default scores (from the pipeline)
        true_p = img.get("relevance_score_page")
        true_c = img.get("relevance_score_context")
        judge_notes = "Manual Review Required"
        
        # If Auto-Label is on and we have the image, ask the Judge
        if auto_label and bid in image_map:
            print(f"[{i+1}/{len(images)}] Judging {bid}...")
            img_bytes = image_map[bid]
            
            # Use standardized processing (Resize/JPEG)
            img_b64 = process_image_params(img_bytes)
            
            # Get Context Text (we need to find it from the report or parquet)
            # For simplicity, we'll use the description as a proxy or empty if not easily available
            # Ideally, we should pass the actual text. 
            # The report JSON has 'reasoning' which implies text context, but not the raw text.
            # We will use the 'reasoning' field from the report as a summary of the text context for the Judge
            # OR we could look up the text blocks from the parquet if we loaded them.
            # Let's use the report's reasoning as a proxy for "what the text was about" to save complexity
            # strictly for this demo.
            
            # BETTER: The prompt expects "TEXT ON PAGE". We don't have that in report.json.
            # We should really get it from the parquet if possible, or just use the VLM's own description?
            # No, the Judge needs the TEXT.
            # Let's try to get text from the parquet too.
            
            # For now, to keep it robust, we will skip the text lookup and just ask the judge 
            # to evaluate "Image Quality/Relevance" based on the *Pipeline's* claim of relevance?
            # No, that defeats the purpose.
            
            # Retrieve Real Context from Parquet if available
            real_page_text = ""
            context_source = "FALLBACK (Summary)"
            
            page_idx = img.get("page_idx")  # <--- RESTORED DEFINITION
            
            if auto_label and parquet_path and 'text_map' in locals():
                real_page_text = text_map.get(page_idx, "")
                if real_page_text:
                    context_source = "PARQUET (Real Text)"
            
            # Fallback to Summary/Reasoning if Parquet text missing
            if not real_page_text:
                # Use the pipeline's own reasoning as a proxy for context
                real_page_text = f"Context Summary: {img.get('reasoning', 'No text available')}"
            
            print(f"   -> Context Source: {context_source} (Len: {len(real_page_text)})")

            judge_resp = get_vlm_judge_score(
                image_data=img_b64, 
                page_text=real_page_text[:1500],  
                context_text=f"Reasoning Provided by Pipeline: {img.get('reasoning', '')}"[:1000]
            )
            
            # Parse Judge Output
            try:
                judge_json = json.loads(judge_resp) if isinstance(judge_resp, str) else judge_resp
                if isinstance(judge_json, dict):
                    true_p = judge_json.get("judge_relevance_page", true_p)
                    true_c = judge_json.get("judge_relevance_context", true_c)
                    judge_notes = f"Judge Reasoning: {judge_json.get('judge_reasoning', 'None')}"
            except:
                print(f"Failed to parse Judge JSON for {bid}")

        entry = {
            "block_id": bid,
            "page_idx": img.get("page_idx"),
            "image_description": str(img.get("image_description", "") or "")[:100] + "...",
            "model_relevance_page": img.get("relevance_score_page"),
            "model_relevance_context": img.get("relevance_score_context"),
            "TRUE_relevance_page": true_p if true_p is not None else 0, 
            "TRUE_relevance_context": true_c if true_c is not None else 0,
            "is_relevant_binary": True if ((true_p or 0) > 4 or (true_c or 0) > 4) else False,
            "judge_notes": judge_notes
        }
        ground_truth.append(entry)
    
    with open(output_path, 'w') as f:
        json.dump(ground_truth, f, indent=4)
    print(f"Template generated at {output_path}.")
    print("ACTION REQUIRED: Open this file and manually verify/correct the 'TRUE_' scores.")

def evaluate(report_path: str, ground_truth_path: str):
    """
    Compares the Report (System Output) against the Ground Truth.
    """
    report = load_json(report_path)
    gt_data = load_json(ground_truth_path)
    
    # Create lookups
    gt_map = {item['block_id']: item for item in gt_data}
    
    y_true_page = []
    y_pred_page = []
    y_true_context = []
    y_pred_context = []
    
    y_true_binary = []
    y_pred_binary = []
    
    confidence_errors = [] # (confidence, absolute_error)
    
    for img in report.get("image_details", []):
        bid = img.get("block_id")
        if bid not in gt_map:
            continue
            
        gt = gt_map[bid]
        
        # Scores
        try:
            pred_p = float(img.get("relevance_score_page") or 0)
        except (ValueError, TypeError):
            pred_p = 0.0
            
        try:
            true_p = float(gt.get("TRUE_relevance_page") or 0)
        except (ValueError, TypeError):
            true_p = 0.0
            
        try:
            pred_c = float(img.get("relevance_score_context") or 0)
        except (ValueError, TypeError):
            pred_c = 0.0
            
        try:
            true_c = float(gt.get("TRUE_relevance_context") or 0)
        except (ValueError, TypeError):
            true_c = 0.0
        
        y_pred_page.append(pred_p)
        y_true_page.append(true_p)
        y_pred_context.append(pred_c)
        y_true_context.append(true_c)
        
        # Binary Classification (Relevant if score >= 5)
        is_rel_pred = (pred_p >= 5) or (pred_c >= 5)
        is_rel_true = (true_p >= 5) or (true_c >= 5)
        
        y_pred_binary.append(is_rel_pred)
        y_true_binary.append(is_rel_true)
        
        # Confidence Analysis
        conf = img.get("confidence_score", 0)
        avg_err = (abs(pred_p - true_p) + abs(pred_c - true_c)) / 2
        confidence_errors.append((conf, avg_err))

    # --- Metrics Calculation ---
    
    print("\n" + "="*40)
    print("   VLM RELEVANCE EVALUATION REPORT   ")
    print("="*40)
    
    # 1. Classification Metrics (Is it relevant?)
    acc = accuracy_score(y_true_binary, y_pred_binary)
    prec = precision_score(y_true_binary, y_pred_binary, zero_division=0)
    rec = recall_score(y_true_binary, y_pred_binary, zero_division=0)
    f1 = f1_score(y_true_binary, y_pred_binary, zero_division=0)
    
    print(f"\n[Binary Classification] (Threshold >= 5)")
    print(f"Accuracy:  {acc:.2f}")
    print(f"Precision: {prec:.2f} (When VLM says 'Relevant', is it?)")
    print(f"Recall:    {rec:.2f} (Did VLM find all relevant images?)")
    print(f"F1-Score:  {f1:.2f}")
    
    # 2. Regression Metrics (How close are the scores?)
    mae_page = mean_absolute_error(y_true_page, y_pred_page)
    mae_context = mean_absolute_error(y_true_context, y_pred_context)
    
    print(f"\n[Score Accuracy] (Mean Absolute Error)")
    print(f"Page Score MAE:    {mae_page:.2f} (Avg distance from truth)")
    print(f"Context Score MAE: {mae_context:.2f}")
    
    # 3. Correlation (Do they go in parallel?)
    corr_page = np.corrcoef(y_true_page, y_pred_page)[0, 1] if len(y_true_page) > 1 else 0
    print(f"\n[Correlation] (Do scores move in parallel?)")
    print(f"Pearson Correlation: {corr_page:.2f} (1.0 = Perfect Alignment)")

    # 4. Confidence Calibration
    print(f"\n[Confidence Check]")
    high_conf_errs = [e for c, e in confidence_errors if c >= 8]
    low_conf_errs = [e for c, e in confidence_errors if c < 5]
    
    avg_hc_err = sum(high_conf_errs)/len(high_conf_errs) if high_conf_errs else 0
    avg_lc_err = sum(low_conf_errs)/len(low_conf_errs) if low_conf_errs else 0
    
    print(f"Avg Error when Confidence is High (8-10): {avg_hc_err:.2f}")
    print(f"Avg Error when Confidence is Low (<5):    {avg_lc_err:.2f}")
    
    if avg_hc_err < avg_lc_err:
        print(">> SUCCESS: Model is more accurate when confident.")
    else:
        print(">> WARNING: Model confidence is not well calibrated.")

    return {
        "accuracy": acc,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "mae_page": mae_page,
        "mae_context": mae_context
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["generate", "eval"], required=True)
    parser.add_argument("--report", required=True, help="Path to pipeline output JSON")
    parser.add_argument("--ground_truth", default="data/ground_truth.json", help="Path to Ground Truth JSON")
    parser.add_argument("--parquet", help="Path to blocks parquet (required for auto-labeling)")
    
    args = parser.parse_args()
    
    if args.mode == "generate":
        generate_ground_truth_template(args.report, args.ground_truth, auto_label=True, parquet_path=args.parquet)
    else:
        evaluate(args.report, args.ground_truth)
