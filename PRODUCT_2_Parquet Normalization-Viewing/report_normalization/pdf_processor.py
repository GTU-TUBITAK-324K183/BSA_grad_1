import fitz  # PyMuPDF
import json
import os
from uuid import uuid4

def extract_text_blocks(pdf_path):
    """
    Extracts text blocks from a PDF file.
    
    Args:
        pdf_path (str): Path to the PDF file.
        
    Returns:
        list: A list of dictionaries representing text blocks.
    """
    blocks = []
    doc = fitz.open(pdf_path)
    
    for page_idx, page in enumerate(doc):
        # Get all text blocks
        # "blocks" output: (x0, y0, x1, y1, "lines in block", block_no, block_type)
        text_instances = page.get_text("blocks")
        
        width = page.rect.width
        height = page.rect.height
        
        for inst in text_instances:
            x0, y0, x1, y1, text, block_no, block_type = inst
            
            # Normalize bbox to 0-1000 scale
            norm_x0 = int((x0 / width) * 1000)
            norm_top = int((y0 / height) * 1000)
            norm_x1 = int((x1 / width) * 1000)
            norm_bottom = int((y1 / height) * 1000)
            
            # Clean text
            clean_text = text.replace('\n', ' ').strip()
            
            if clean_text:
                blocks.append({
                    "type": "text",
                    "text": clean_text,
                    "bbox": [norm_x0, norm_top, norm_x1, norm_bottom],
                    "page_idx": page_idx
                })
                
    doc.close()
    return blocks

def extract_images(pdf_path, output_dir):
    """
    Extracts images from a PDF file and saves them to the output directory.
    
    Args:
        pdf_path (str): Path to the PDF file.
        output_dir (str): Directory where extracted images will be saved.
        
    Returns:
        list: A list of dictionaries representing image blocks.
    """
    image_info = []
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    doc = fitz.open(pdf_path)
    
    for page_idx, page in enumerate(doc):
        image_list = page.get_images(full=True)
        
        width = page.rect.width
        height = page.rect.height
        
        for img_index, img in enumerate(image_list):
            xref = img[0]
            try:
                base_image = doc.extract_image(xref)
                image_bytes = base_image["image"]
                image_ext = base_image["ext"]
                
                # Get image bbox
                # This is a bit tricky in PyMuPDF as images are drawn commands
                # We can try to find the image rect on the page
                rects = page.get_image_rects(xref)
                
                if not rects:
                    continue
                    
                # Use the first occurrence for now
                rect = rects[0]
                x0, y0, x1, y1 = rect
                
                norm_x0 = int((x0 / width) * 1000)
                norm_top = int((y0 / height) * 1000)
                norm_x1 = int((x1 / width) * 1000)
                norm_bottom = int((y1 / height) * 1000)
                
                img_filename = f"{uuid4().hex}.{image_ext}"
                img_path = os.path.join(output_dir, img_filename)
                
                with open(img_path, "wb") as f:
                    f.write(image_bytes)
                
                # Store relative path for portability
                # We assume the structure will be processed later
                image_info.append({
                    "type": "image",
                    "img_path": f"images/{img_filename}",
                    "bbox": [norm_x0, norm_top, norm_x1, norm_bottom],
                    "page_idx": page_idx
                })
            except Exception as e:
                # Catch image extraction errors to prevent full failure
                print(f"Warning: Failed to extract image index {img_index} on page {page_idx}: {e}")
                continue
            
    doc.close()
    return image_info

def process_pdf_to_mineru_format(pdf_path, output_dir, callback=print):
    """
    Processes a PDF file and generates content_list.json and middle.json
    in a structure similar to MinerU output.
    
    Args:
        pdf_path (str): Path to the input PDF file.
        output_dir (str): output directory (will contain 'auto' folder).
        callback (func): Callback function for logging.
    """
    pdf_name = os.path.splitext(os.path.basename(pdf_path))[0]
    
    # Create directory structure
    # output_dir/
    #   auto/
    #     images/
    #     pdf_name_content_list.json
    #     pdf_name_middle.json
    
    auto_dir = os.path.join(output_dir, "auto")
    images_dir = os.path.join(auto_dir, "images")
    
    if not os.path.exists(images_dir):
        os.makedirs(images_dir)
        
    callback(f"Processing {pdf_path}...")
    
    try:
        # Extract Text
        text_blocks = extract_text_blocks(pdf_path)
        callback(f"Extracted {len(text_blocks)} text blocks.")
        
        # Extract Images
        image_blocks = extract_images(pdf_path, images_dir)
        callback(f"Extracted {len(image_blocks)} images.")
        
        # Combine and Sort
        all_blocks = text_blocks + image_blocks
        # Sort by page_idx, then top (y)
        all_blocks.sort(key=lambda b: (b['page_idx'], b['bbox'][1]))
        
        # Save content_list.json
        content_list_path = os.path.join(auto_dir, f"{pdf_name}_content_list.json")
        with open(content_list_path, 'w', encoding='utf-8') as f:
            json.dump(all_blocks, f, indent=4, ensure_ascii=False)
            
        # Save dummy middle.json
        middle_json_path = os.path.join(auto_dir, f"{pdf_name}_middle.json")
        dummy_middle = {
            "doc_id": pdf_name,
            "pages": [] 
        }
        with open(middle_json_path, 'w', encoding='utf-8') as f:
            json.dump(dummy_middle, f, indent=4, ensure_ascii=False)
            
        callback(f"Done. Output saved to {output_dir}")
        return True, f"Successfully processed in {output_dir}"
        
    except Exception as e:
        error_msg = f"Error processing PDF: {e}"
        callback(error_msg)
        return False, error_msg
