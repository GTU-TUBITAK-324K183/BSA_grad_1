import json
import os
import random

SAMPLE_DIR = "samples"

def analyze_pair(report_name):
    print(f"\n{'='*20} ANALYZING: {report_name} {'='*20}")
    report_path = os.path.join(SAMPLE_DIR, f"{report_name}_report.json")
    gt_path = os.path.join(SAMPLE_DIR, f"{report_name}_ground_truth.json")
    
    if not os.path.exists(report_path) or not os.path.exists(gt_path):
        print("Missing file(s).")
        return

    with open(report_path, 'r', encoding='utf-8') as f:
        report_data = json.load(f)
    with open(gt_path, 'r', encoding='utf-8') as f:
        gt_data = json.load(f)

    # Map GT by block_id
    gt_map = {item['block_id']: item for item in gt_data}
    
    images = report_data.get("image_details", [])
    print(f"Total Images: {len(images)}")
    
    # Calculate agreement stats briefly
    agreements = 0
    disagreements = 0
    
    # Pick interesting samples: 1 Agreement, 1 Disagreement, 1 Random
    sample_agreement = None
    sample_disagreement = None
    sample_random = None
    
    for img in images:
        bid = img.get("block_id")
        gt = gt_map.get(bid)
        if not gt: continue
        
        p_score = img.get("relevance_score_page", 0)
        j_score = gt.get("TRUE_relevance_page", 0)
        
        # Binary (Threshold 5)
        p_rel = p_score >= 5
        j_rel = j_score >= 5
        
        if p_rel == j_rel:
            agreements += 1
            if not sample_agreement: sample_agreement = (img, gt)
        else:
            disagreements += 1
            if not sample_disagreement: sample_disagreement = (img, gt)
            
    # Fallback if no disagreement found
    if not sample_disagreement:
        sample_disagreement = (images[0], gt_map[images[0]['block_id']]) # Just pick first
        
    print(f"Agreement Rate: {agreements}/{len(images)} ({agreements/len(images)*100:.1f}%)")
    
    def print_case(title, pair):
        if not pair: return
        img, gt = pair
        bid = img.get("block_id")
        desc = img.get("image_description", "")[:100] + "..."
        p_page = img.get("relevance_score_page")
        j_page = gt.get("TRUE_relevance_page")
        reason = img.get("reasoning", "")[:150] + "..."
        judge_note = gt.get("judge_notes", "")
        
        print(f"\n--- {title} [{bid}] ---")
        print(f"View: {desc}")
        print(f"SCORES: Pipeline={p_page} vs Judge={j_page}")
        print(f"Pipeline Reasoning: {reason}")
        print(f"Judge Note: {judge_note}")

    print_case("SAMPLE MATCH ✅", sample_agreement)
    print_case("SAMPLE MISMATCH ❌ (or random)", sample_disagreement)

reports = ["AkademiCevre_IR_2021", "Akbank_IR_2023", "Akenerji_IR_2021"]
for r in reports:
    analyze_pair(r)
