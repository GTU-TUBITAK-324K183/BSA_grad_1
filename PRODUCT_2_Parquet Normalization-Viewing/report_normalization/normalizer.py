import os
import json
import re
import pandas as pd
import glob
from uuid import uuid4

# Default Configuration
DEFAULT_LABEL_STUDIO_IMAGE_BASE_PATH = '/data/local-files/?d='

def process_report_data(report_path):
    """
    Processes a single report directory to generate Blocks and Relations tables.
    
    Args:
        report_path (str): Absolute path to the report directory (containing 'auto' folder).
        
    Returns:
        tuple: (blocks_df, relations_df) as pandas DataFrames, or (None, None) if files missing.
    """
    report_name = os.path.basename(report_path)
    
    # File paths adjusted for the 'auto' subdirectory
    auto_dir = os.path.join(report_path, 'auto')
    
    content_list_files = glob.glob(os.path.join(auto_dir, '*_content_list.json'))
    middle_json_files = glob.glob(os.path.join(auto_dir, '*_middle.json'))
    
    if not content_list_files or not middle_json_files:
        raise FileNotFoundError(f"Missing required JSON files in {auto_dir}")
        
    content_list_path = content_list_files[0]
    middle_json_path = middle_json_files[0]
    
    # Load data
    with open(content_list_path, 'r', encoding='utf-8') as f:
        content_list = json.load(f)
    with open(middle_json_path, 'r', encoding='utf-8') as f:
        middle_json = json.load(f)

    # --- Blocks Table ---
    blocks_data = []
    for i, item in enumerate(content_list):
        doc_id = report_name
        page_idx = item.get('page_idx', -1)
        block_id = f"{doc_id}-P{page_idx}-B{i}"
        
        block_type = item.get('type')
        is_visual = block_type in ['image', 'table', 'equation']
        
        # Extract HTML content strategy (simplified)
        html_content = None
        if block_type in ['table', 'equation']:
            pass 

        # Read image data if the block is visual
        image_data = None
        img_path = item.get('img_path')
        if is_visual and img_path:
            full_img_path = os.path.join(auto_dir, img_path) # img_path is relative to auto/ usually?
            # Check if img_path already includes 'auto' or is relative to it.
            # In process_pdf.py: img_path = "images/{img_filename}"
            # So full path is auto_dir + img_path
            
            # Use os.path.normpath to handle potential double separators
            full_img_path = os.path.normpath(os.path.join(auto_dir, img_path))
            
            if os.path.exists(full_img_path):
                with open(full_img_path, 'rb') as f:
                    image_data = f.read()

        blocks_data.append({
            'doc_id': doc_id,
            'block_id': block_id,
            'page_idx': page_idx,
            'type': block_type,
            'bbox_normalized': item.get('bbox'),
            'content_text': item.get('text', ''),
            'is_visual': is_visual,
            'img_path': img_path,
            'html_content': html_content,
            'image_data': image_data
        })
    
    blocks_df = pd.DataFrame(blocks_data)

    # --- Relations Table ---
    relations_data = []
    visual_blocks = blocks_df[blocks_df['is_visual'] == True]

    for _, visual_block in visual_blocks.iterrows():
        page_num = visual_block['page_idx']
        page_blocks = blocks_df[blocks_df['page_idx'] == page_num]
        
        # 1. Caption detection (sequential match)
        next_blocks = page_blocks[page_blocks.index > visual_block.name]
        if not next_blocks.empty:
            caption_block = next_blocks.iloc[0]
            if caption_block['type'] == 'text':
                relations_data.append({
                    'source_block_id': visual_block['block_id'],
                    'target_block_id': caption_block['block_id'],
                    'relation_type': 'caption',
                    'is_positive': True
                })

        # 2. Explicit reference detection (regex)
        for _, text_block in page_blocks[page_blocks['type'] == 'text'].iterrows():
            if re.search(r'(Figure|Table)\s*\d+', text_block['content_text'], re.IGNORECASE):
                 relations_data.append({
                    'source_block_id': visual_block['block_id'],
                    'target_block_id': text_block['block_id'],
                    'relation_type': 'explicit_reference',
                    'is_positive': True
                })

    relations_df = pd.DataFrame(relations_data)
    
    return blocks_df, relations_df

def generate_label_studio_task(blocks_df, report_name, image_base_path=DEFAULT_LABEL_STUDIO_IMAGE_BASE_PATH):
    """
    Generates a Label Studio task dictionary from the Blocks table.
    """
    task = {
        "data": {
            "images": []
        },
        "predictions": [{
            "result": []
        }]
    }

    # Group by page to create page-specific image paths
    # Note: This assumes page images exist and are named in a specific way.
    # If the pipeline only extracted crops, this might effectively point to full page screenshots
    # if they were generated. The current logic in main.py assumed they exist.
    for page_idx, _ in blocks_df.groupby('page_idx'):
        image_path = os.path.join(image_base_path, report_name, f"page_{page_idx+1:03d}.jpg")
        task['data']['images'].append(image_path)

    for _, row in blocks_df.iterrows():
        bbox = row['bbox_normalized']
        if not bbox or len(bbox) != 4:
            continue
            
        # Convert 0-1000 scale to 0-100 for Label Studio
        x, y, x2, y2 = bbox
        width = (x2 - x) / 10.0
        height = (y2 - y) / 10.0
        x = x / 10.0
        y = y / 10.0

        prediction_item = {
            "id": row['block_id'],
            "from_name": "bbox",
            "to_name": "image",
            "type": "rectanglelabels",
            "value": {
                "x": x,
                "y": y,
                "width": width,
                "height": height,
                "rectanglelabels": [row['type']]
            },
            "item_index": row['page_idx']
        }
        task['predictions'][0]['result'].append(prediction_item)
        
    return task

def normalize_report_batch(input_dir, output_dir, label_studio_base_path=DEFAULT_LABEL_STUDIO_IMAGE_BASE_PATH, output_callback=print):
    """
    Runs the normalization pipeline on all subdirectories in input_dir.
    
    Args:
        input_dir (str): Root directory containing report folders.
        output_dir (str): Directory where output files will be saved.
        label_studio_base_path (str): Base URL/Path for Label Studio images.
        output_callback (func): Function to print/log messages.
    """
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    output_callback(f"Starting normalization on {input_dir} -> {output_dir}")
    
    report_folders = [f.path for f in os.scandir(input_dir) if f.is_dir()]
    
    results = []
    
    for report_path in report_folders:
        report_name = os.path.basename(report_path)
        output_callback(f"Processing Report: {report_name}")
        
        try:
            # Module 1: Data Normalization
            blocks_df, relations_df = process_report_data(report_path)
            
            blocks_out = os.path.join(output_dir, f"{report_name}_normalized_blocks.parquet")
            relations_out = os.path.join(output_dir, f"{report_name}_normalized_relations.parquet")
            
            blocks_df.to_parquet(blocks_out, index=False)
            relations_df.to_parquet(relations_out, index=False)
            
            # Module 2: Label Studio
            ls_task = generate_label_studio_task(blocks_df, report_name, label_studio_base_path)
            ls_out = os.path.join(output_dir, f"{report_name}_normalized_labelstudio.jsonl")
            
            with open(ls_out, 'w', encoding='utf-8') as f:
                json.dump(ls_task, f)
                
            results.append({
                "report": report_name,
                "status": "success",
                "blocks_count": len(blocks_df)
            })
            output_callback(f"  Saved outputs for {report_name}")
            
        except Exception as e:
            output_callback(f"  ERROR processing {report_name}: {e}")
            results.append({
                "report": report_name,
                "status": "failed",
                "error": str(e)
            })
            
    return results
