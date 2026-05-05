import pyarrow.parquet as pq
import io
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

@dataclass
class ReportBlock:
    doc_id: str
    block_id: str
    page_idx: int
    type: str
    content_text: str
    bbox_normalized: List[float]
    image_data: Optional[bytes] = None

class ReportLoader:
    def __init__(self, blocks_path: str):
        """
        Initialize the loader with the path to the blocks parquet file.
        """
        self.blocks_path = blocks_path
        try:
            # Read using PyArrow Table
            table = pq.read_table(blocks_path)
            # Convert to list of dictionaries for iteration
            self.rows = table.to_pylist()
        except Exception as e:
            # Fallback to pandas if pyarrow fails (e.g. local environment issues)
            # This is useful for development/verification where local pyarrow might be broken
            # but pandas is available.
            print(f"DEBUG: PyArrow read failed ({e}). Falling back to Pandas (fastparquet).")
            import pandas as pd
            try:
                df = pd.read_parquet(blocks_path, engine='fastparquet')
            except ImportError:
                 # If fastparquet is missing, try default (which might be pyarrow again, but better than nothing)
                 df = pd.read_parquet(blocks_path)
            self.rows = df.to_dict('records')
    
    def get_blocks(self) -> List[ReportBlock]:
        """
        Retrieve all blocks from the report as ReportBlock objects.
        """
        blocks = []
        for row in self.rows:
            # Handle image data which might be None or bytes
            img_data = row.get('image_data')
            # Check for None explicitly (pyarrow returns None for nulls)
            if img_data is None:
                img_data = None
                
            block = ReportBlock(
                doc_id=row['doc_id'],
                block_id=row['block_id'],
                page_idx=row['page_idx'],
                type=row['type'],
                content_text=row['content_text'],
                bbox_normalized=row['bbox_normalized'], # pyarrow handles lists natively
                image_data=img_data
            )
            blocks.append(block)
        return blocks

    def get_text_blocks(self) -> List[ReportBlock]:
        """
        Filter and return only text blocks.
        """
        return [b for b in self.get_blocks() if b.type == 'text']

    def get_image_blocks(self) -> List[ReportBlock]:
        """
        Filter and return only image blocks.
        """
        return [b for b in self.get_blocks() if b.type == 'image']

    def get_table_blocks(self) -> List[ReportBlock]:
        """
        Filter and return only table blocks.
        """
        return [b for b in self.get_blocks() if b.type == 'table']
