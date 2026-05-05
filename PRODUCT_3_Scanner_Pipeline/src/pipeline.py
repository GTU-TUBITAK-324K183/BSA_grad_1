import os
import time
import json
import argparse
import traceback
from typing import Dict, Any, List
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
from src.data_loader import ReportLoader
from src.toc_extractor import TOCExtractor
from src.image_analyzer import ImageRelationAnalyzer
from src.greenwashing_detector import GreenwashingDetector

class GreenwashingPipeline:
    def __init__(self, data_dir: str, output_dir: str):
        self.data_dir = data_dir
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        
        self.image_analyzer = ImageRelationAnalyzer()
        self.detector = GreenwashingDetector()

    def process_report(self, report_name: str, company_summary: str, max_images: int = None):
        """
        Process a single report.
        report_name: e.g., "AdanaCimento_IR_2016"
        max_images: Optional[int] - Limit number of images to process (useful for testing)
        """
        # Construct file paths
        # Assuming format: {Name}_normalized_blocks.parquet
        blocks_path = os.path.join(self.data_dir, f"{report_name}_normalized_blocks.parquet")
        
        if not os.path.exists(blocks_path):
            print(f"File not found: {blocks_path}")
            return

        print(f"Processing {report_name}...")
        start_time = time.time()
        
        # 1. Load Data
        loader = ReportLoader(blocks_path)
        blocks = loader.get_blocks()
        text_blocks = loader.get_text_blocks()
        image_blocks = loader.get_image_blocks()
        
        # 2. Extract TOC
        toc_extractor = TOCExtractor(blocks)
        toc_content = toc_extractor.get_toc_content()
        print(f"TOC extracted (length: {len(toc_content)})")
        
        # 3. Analyze Images (Process all images)
        image_analyses = []
        total_images = len(image_blocks)
        
        if max_images:
            print(f"Limit set: Processing first {max_images} images only.")
            image_blocks = image_blocks[:max_images]
            total_images = len(image_blocks)
            
        tqdm.write(f"Found {len(loader.get_image_blocks())} images in {report_name} (processing {total_images})")
        
        # Use tqdm for image progress, dynamic formatting
        # PARALLELIZATION: Use ThreadPoolExecutor to send multiple requests to Ollama at once
        # Reduced workers to match OLLAMA_NUM_PARALLEL (4) to prevent queue timeouts and thrashing.
        max_workers = 4 
        
        print(f"DEBUG: Starting pool with {max_workers} workers. Submitting {total_images} tasks...")
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_img = {}
            
            for i, img_block in enumerate(image_blocks):
                # tqdm.write(f"Submitting image {i}...") # Debug log
                # 1. Page Context
                page_text_blocks = [b for b in text_blocks if b.page_idx == img_block.page_idx]
                
                # 2. Extended Context (Prev, Curr, Next)
                extended_text_blocks = [
                    b for b in text_blocks 
                    if b.page_idx in [img_block.page_idx - 1, img_block.page_idx, img_block.page_idx + 1]
                ]
                
                # Submit task
                future = executor.submit(self.image_analyzer.analyze_block_relation, img_block, page_text_blocks, extended_text_blocks)
                future_to_img[future] = (img_block, i)

            # Process results as they complete
            # Removed leave=False so the bar persists
            for future in tqdm(as_completed(future_to_img), total=total_images, desc=f"Analyzing {report_name}", unit="img"):
                img_block, idx = future_to_img[future]
                try:
                    analysis = future.result()
                    
                    # Add metadata
                    analysis['page_idx'] = img_block.page_idx
                    analysis['block_id'] = img_block.block_id
                    
                    image_analyses.append(analysis)
                except Exception as e:
                    tqdm.write(f"Error analyzing image: {e}")

        # Sort by page_idx to maintain order
        image_analyses.sort(key=lambda x: x.get('page_idx', 0))
            
        tqdm.write(f"Analyzed {len(image_analyses)} images")
        
        # 4. Detect Greenwashing (or just save the detailed analysis)
        # The user wants to see the image analysis primarily.
        # We can still run the detector for a summary, but the image_analyses list is the key output now.
        result = self.detector.detect(company_summary, toc_content, image_analyses)
        
        # Add the detailed image analyses to the result
        result['image_details'] = image_analyses
        
        # 5. Save Results
        output_path = os.path.join(self.output_dir, f"{report_name}_report.json")
        
        end_time = time.time()
        duration = end_time - start_time
        result['processing_duration_seconds'] = duration
        
        with open(output_path, 'w') as f:
            json.dump(result, f, indent=4)
        print(f"Report saved to {output_path}")
        print(f"✓ Completed {report_name} in {duration:.2f} seconds.")
        
        return result

    def load_company_summaries(self, summary_path: str) -> Dict[str, str]:
        """
        Load company summaries from a JSON file.
        """
        if not os.path.exists(summary_path):
            print(f"Summary file not found: {summary_path}")
            return {}
        
        with open(summary_path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def get_company_name_from_filename(self, filename: str) -> str:
        """
        Extract company name from filename.
        Expected format: {CompanyName}_IR_{Year}_...
        """
        return filename.split('_IR_')[0]

    def run(self, summary_path: str = "companysummary.json", limit: int = None):
        """
        Run the pipeline on all reports in the data directory.
        """
        summaries = self.load_company_summaries(summary_path)
        
        # List all parquet files
        files = [f for f in os.listdir(self.data_dir) if f.endswith("_normalized_blocks.parquet")]
        
        if limit:
            files = files[:limit]
            print(f"Limit applied: Processing first {limit} files.")
            
        print(f"Found {len(files)} reports to process.")
        
        # Outer progress bar for reports
        for filename in tqdm(files, desc="Total Progress"):
            try:
                # Extract report name (basename without extension)
                report_name = filename.replace("_normalized_blocks.parquet", "")
                
                # Check if already exists to skip (optional, but good for resuming)
                output_path = os.path.join(self.output_dir, f"{report_name}_report.json")
                if os.path.exists(output_path):
                    # tqdm.write(f"Skipping {report_name} (already exists)")
                    # continue
                    pass # Overwrite for now as requested

                # Extract company name for summary lookup
                company_name = self.get_company_name_from_filename(filename)
                
                # Handle potential encoding/normalization issues if keys don't match exactly
                summary = summaries.get(company_name)
                if not summary:
                    # Try simple fuzzy match (case insensitive)
                    for k, v in summaries.items():
                        if k.lower() in company_name.lower():
                            summary = v
                            break
                
                if not summary:
                    tqdm.write(f"WARNING: Summary not found for {company_name}. Using default.")
                    summary = "Company summary not available."
                
                self.process_report(report_name, summary)
                
            except Exception as e:
                tqdm.write(f"ERROR processing {filename}: {e}")
                traceback.print_exc()
                # Continue to next file

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Greenwashing Detection Pipeline")
    parser.add_argument("--data_dir", default="data", help="Directory containing parquet files")
    parser.add_argument("--output_dir", default="results", help="Directory to save JSON results")
    parser.add_argument("--summary_file", default="companysummary.json", help="Path to company summaries")
    parser.add_argument("--limit", type=int, help="Limit number of reports to process")
    
    args = parser.parse_args()
    
    pipeline = GreenwashingPipeline(data_dir=args.data_dir, output_dir=args.output_dir)
    pipeline.run(summary_path=args.summary_file, limit=args.limit)
