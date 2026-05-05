from typing import List, Optional
from src.data_loader import ReportBlock

class TOCExtractor:
    def __init__(self, blocks: List[ReportBlock]):
        self.blocks = blocks

    def find_toc_page(self) -> Optional[int]:
        """
        Identify the page number of the Table of Contents.
        Returns the page index (0-based) or None if not found.
        """
        # Sort blocks by page and then by vertical position (top to bottom)
        # Note: bbox is usually [x, y, w, h] or similar. Assuming y is the second element.
        # Let's verify bbox format if needed, but usually sorting by page is enough for page-level detection.
        
        # Keywords to look for
        keywords = ["table of contents", "contents", "içindekiler", "icindekiler", "içerik", "icerik", "index", "dizin"]
        
        # Check first 10 pages
        for page_idx in range(10):
            page_blocks = [b for b in self.blocks if b.page_idx == page_idx and b.type == 'text']
            
            # Combine text on the page
            page_text = " ".join([b.content_text.lower() for b in page_blocks])
            
            # Check for keywords
            # We want to be a bit strict, maybe the keyword should be in the first few blocks or standalone
            # For now, simple containment in the first chunk of text
            
            if any(keyword in page_text[:500] for keyword in keywords):
                return page_idx
                
        return None

    def get_toc_content(self) -> str:
        """
        Get the text content of the TOC page(s).
        """
        page_idx = self.find_toc_page()
        if page_idx is None:
            return ""
            
        toc_blocks = [b for b in self.blocks if b.page_idx == page_idx and b.type == 'text']
        # Sort by vertical position (y)
        # Assuming bbox_normalized is [x, y, w, h]
        toc_blocks.sort(key=lambda b: b.bbox_normalized[1] if b.bbox_normalized else 0)
        
        return "\n".join([b.content_text for b in toc_blocks])
