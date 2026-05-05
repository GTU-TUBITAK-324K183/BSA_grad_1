import math
import os
import json
import requests
from typing import List, Dict, Any, Tuple

class LayoutAnalyzer:
    def __init__(self):
        self.prominence_scorer = WeightedProminence()
        self.intent_analyzer = ContextualIntent()
        
    def analyze(self, bbox_normalized: List[float], image_bytes: bytes = None) -> Dict[str, Any]:
        """
        Analyzes the layout prominence of a block.
        bbox_normalized: [x0, y0, x1, y1]
        """
        if not bbox_normalized or len(bbox_normalized) != 4:
            return {
                "layout_score_prominence": 0.0,
                "layout_score_intent": 0.0,
                "layout_reasoning": "Invalid or missing bounding box"
            }
        
        # 1. Normalize Coordinates (Fix for absolute pixel values)
        # Check if values are likely not normalized (e.g., > 1.0)
        x0, y0, x1, y1 = bbox_normalized
        if max(x0, y0, x1, y1) > 1.1:
            # Heuristic: Assume 1000x1414 sized page (A4-ish point approximations or PDF units)
            # Or assume the max observed is the page size? 
            # Safer: Normalization constant. Let's use 1000 as base divisor or try to guess.
            # Many PDF miners use 600-800 width.
            # Let's use W=1000, H=1000 to keep it safe 0-1 range.
            # Ideally we'd have page dims, but we don't.
            NORM_W = 1000.0
            NORM_H = 1200.0 # Slightly taller
            
            x0 /= NORM_W
            x1 /= NORM_W
            y0 /= NORM_H
            y1 /= NORM_H
            
            # Clamp to 0-1
            x0 = max(0.0, min(1.0, x0))
            y0 = max(0.0, min(1.0, y0))
            x1 = max(0.0, min(1.0, x1))
            y1 = max(0.0, min(1.0, y1))
            
            bbox_normalized = [x0, y0, x1, y1]
            
        prominence_result = self.prominence_scorer.calculate_score(bbox_normalized)
        
        # Rename key for clarity
        layout_score = prominence_result.pop("layout_score", 0.0)
        prominence_result["layout_score_prominence"] = layout_score
        
        # Merge with Intent Analysis
        intent_result = self.intent_analyzer.analyze(bbox_normalized)
        intent_score = intent_result.pop("intent_score", 0.5)
        intent_result["layout_score_intent"] = intent_score
        
        result = prominence_result
        result.update(intent_result)
        
        return result

class ContextualIntent:
    def __init__(self, model: str = "llava"):
        self.model = model
        self.api_url = f"{os.getenv('OLLAMA_HOST', 'http://localhost:11434')}/api/generate"
        self.roles = {
            "HERO_HEADER": 1.0,
            "MAIN_FIGURE": 0.8,
            "SIDEBAR_SUPPORT": 0.5,
            "DECORATION_ICON": 0.2
        }
        
    def analyze(self, bbox_normalized: List[float]) -> Dict[str, Any]:
        """
        AI-based intent analysis using the user-provided prompt template.
        bbox_normalized: [x0, y0, x1, y1]
        """
        if not bbox_normalized:
            return {"role": "Unknown", "score": 0.5, "reasoning": "No bbox"}
            
        # Convert [x0, y0, x1, y1] to [x, y, w, h]
        x0, y0, x1, y1 = bbox_normalized
        w = x1 - x0
        h = y1 - y0
        
        # Construct Prompt
        prompt = f"""
You are an expert Document Layout Analysis AI. Your task is to classify the role of an image on a page based on its bounding box coordinates and page dimensions.

You must choose exactly one category from the list below and assign its corresponding Prominence Score:

1. "HERO_HEADER": Image spans the top width of the page or is a major cover image. (Score: 1.0)
2. "MAIN_FIGURE": Substantial image within the central text flow. (Score: 0.8)
3. "SIDEBAR_SUPPORT": Narrow image in a side column or margin. (Score: 0.5)
4. "DECORATION_ICON": Very small image, logo, page number background, or footer element. (Score: 0.2)

Input Data Format:
- Page Size: [1.0, 1.0] (Normalized)
- Image Bounding Box: [{x0:.2f}, {y0:.2f}, {w:.2f}, {h:.2f}] (Top-Left is 0,0)

Output Format:
Provide ONLY a valid JSON object. Do not write explanations.
{{
  "role": "CATEGORY_NAME",
  "score": FLOAT_VALUE
}}
"""
        
        try:
            response = requests.post(
                self.api_url,
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json"
                },
                timeout=180
            )
            response.raise_for_status()
            result = response.json().get("response", "{}")
            data = json.loads(result)
            
            # Validate output or fallback
            return {
                "role": data.get("role", "Unknown"),
                "intent_score": data.get("score", 0.5), # Default to medium impact if parsing fails
                "layout_reasoning_intent": f"Classified as {data.get('role')} based on bbox"
            }
            
        except Exception as e:
            print(f"Layout Role Classifier Error: {e}")
            return {
                "role": "Error",
                "intent_score": 0.5,
                "layout_reasoning_intent": f"LLM Call Failed: {str(e)}"
            }

class WeightedProminence:
    def __init__(self, weight_size: float = 0.4, weight_position: float = 0.6):
        self.w_size = weight_size
        self.w_pos = weight_position
        
        # Define "Golden Zone" (Top-Center preference)
        # We assume the most important content is often near the top and centered.
        self.golden_x = 0.5
        self.golden_y = 0.25 # Top quarter
        
    def calculate_score(self, bbox: List[float]) -> Dict[str, Any]:
        x0, y0, x1, y1 = bbox
        
        # 1. Size Score (Area)
        width = max(0, x1 - x0)
        height = max(0, y1 - y0)
        area = width * height
        # Sigmoid-like scaling for area? Or linear? 
        # Large images (half page) should be ~1.0. Small icons ~0.1.
        # Let's simple clamp: area of 0.5 (half page) = 1.0 score.
        size_score = min(1.0, area * 2.0)
        
        # 2. Position Score (Distance to Golden Zone)
        center_x = (x0 + x1) / 2
        center_y = (y0 + y1) / 2
        
        # Euclidean distance to golden point
        dist = math.sqrt((center_x - self.golden_x)**2 + (center_y - self.golden_y)**2)
        
        # Max possible distance is approx sqrt(0.5^2 + 0.75^2) ~= 0.9
        # Invert distance so close = 1.0
        # Be forgiving: dist < 0.2 is perfect.
        pos_score = max(0.0, 1.0 - dist)
        
        # 3. Final Weighted Score
        final_score = (self.w_size * size_score) + (self.w_pos * pos_score)
        
        # Sanity check ranges
        final_score = max(0.0, min(1.0, final_score))
        
        return {
            "layout_score": round(final_score, 2),
            "layout_details": {
                "size_score": round(size_score, 2),
                "pos_score": round(pos_score, 2),
                "area": round(area, 3),
                "center": (round(center_x, 2), round(center_y, 2))
            },
            "layout_reasoning_prominence": f"Size: {size_score:.2f}, Position: {pos_score:.2f} (Dist to GoldenZone: {dist:.2f})"
        }
