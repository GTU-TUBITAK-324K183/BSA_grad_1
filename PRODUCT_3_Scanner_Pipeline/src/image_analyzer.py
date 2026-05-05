import os
import requests
import base64
import json
from typing import Dict, Any
from io import BytesIO
from PIL import Image
from src.layout_analyzer import LayoutAnalyzer

class ImageRelationAnalyzer:
    def __init__(self, model_name: str = "llava"):
        self.model_name = model_name
        base_url = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.api_url = f"{base_url}/api/generate"

    def analyze(self, image_bytes: bytes, page_text: str, extended_text: str) -> Dict[str, Any]:
        """
        Analyze the image to get a description and relevance scores.
        """
        print(f"DEBUG: sending image to {self.model_name}...")
        try:
            # Resize and process image
            image = Image.open(BytesIO(image_bytes))
            # Convert to RGB to ensure compatibility (e.g. drop Alpha channel)
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Resize if dimension > 1024
            max_dim = 1024
            if max(image.size) > max_dim:
                ratio = max_dim / max(image.size)
                new_size = (int(image.size[0] * ratio), int(image.size[1] * ratio))
                image = image.resize(new_size, Image.Resampling.LANCZOS) # Use LANCZOS for quality
            
            # Save to buffer as JPEG
            buffered = BytesIO()
            image.save(buffered, format="JPEG", quality=85)
            img_b64 = base64.b64encode(buffered.getvalue()).decode('utf-8')
            
            prompt = f"""
            You are an AI auditor analyzing images in corporate sustainability reports. 
            **YOUR GOAL**: Identify if images provide **FACTUAL EVIDENCE** or are just **GENERIC DECORATION**.

            Text on the Same Page:
            "{page_text[:1000]}..."
            
            Text in Extended Context (Previous, Current, Next Pages):
            "{extended_text[:2000]}..."
            
            Task:
            1. **Describe the image**: What is shown?
            2. **Rate Confidence**: Score 1-10.
            3. **Rate Relevance**: Score 0-10.
            4. **Rate Stock Quality**: Score 1-10 (10 = Generic Stock Photo).

            **SCORING RULES (NUANCED)**:
            1. **Distinguish Decoration vs. Information**:
                - **Generic Stock (PENALIZE)**: Random people shaking hands, generic sprouts, globes, smiling models, vague artistic metaphors. -> **Max Relevance: 3**.
                - **Informational (REWARD)**: Charts, Maps, Screenshots, Infographics, Tables. -> **High Relevance (7-10)** if they contain readable data/text.
                - **Evidentiary (REWARD)**: Photos of specific facilities, real sites, identifiable employees. -> **High Relevance (8-10)**.

            2. **The "Data Exception"**:
                - If the image contains **SPECIFIC NUMBERS, NAMES, or DATA** (e.g., "1.4 million", "Stratum", "2024"), it is **NOT** a generic stock photo, even if it looks like a clean vector graphic. 
                - **DO NOT CAP** relevance for charts/maps/infographics.
            
            3. **Greenwashing Check**:
                - We are looking for **EVIDENCE**. A map showing *specific* supply chain issues (like the one discussed) is **CRITICAL EVIDENCE**. Rate it HIGH (8-10).
                - Only penalize if the image is truly *void of information* (e.g., a shiny 3D globe with no labels).

            Return ONLY a JSON object with these keys:
            - "image_description": string
            - "confidence_score": number (1-10)
            - "relevance_score_page": number (0-10)
            - "relevance_score_context": number (0-10)
            - "stock_score": number (1-10, High = Bad/Generic)
            - "reasoning": string (Explain judgement: Is it empty decoration or data-rich?)
            """

            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "images": [img_b64],
                "stream": False,
                "format": "json"
            }
            
            # Increased timeout to 600s to handle queuing delays
            response = requests.post(self.api_url, json=payload, timeout=600)
            response.raise_for_status()
            
            result = response.json()
            response_text = result.get("response", "{}")
            
            # Clean response text (remove markdown fences if present)
            response_text = response_text.replace("```json", "").replace("```", "").strip()
            
            try:
                analysis = json.loads(response_text)
            except json.JSONDecodeError:
                # Fallback: Try to find the first { and last }
                try:
                    start = response_text.find("{")
                    end = response_text.rfind("}") + 1
                    if start != -1 and end != -1:
                        json_str = response_text[start:end]
                        analysis = json.loads(json_str)
                    else:
                        raise ValueError("No JSON found")
                except Exception:
                    analysis = {
                        "image_description": response_text[:500], # Truncate if too long
                        "confidence_score": 0,
                        "relevance_score_page": 0,
                        "relevance_score_context": 0,
                        "reasoning": "Failed to parse JSON. Raw output captured.",
                        "raw_output": response_text
                    }
                analysis = {
                    "image_description": response_text[:500],
                    "confidence_score": 0,
                    "relevance_score_page": 0,
                    "relevance_score_context": 0,
                    "reasoning": "Failed to parse JSON",
                    "raw_output": response_text
                }
                
            analysis["model_used"] = self.model_name
            return analysis

        except Exception as e:
            print(f"Error calling Ollama: {e}")
            return {
                "error": str(e),
                "mock": True
            }

    def analyze_block_relation(self, image_block, page_text_blocks, extended_text_blocks) -> Dict[str, Any]:
        """
        Helper to analyze an image block against page and extended context.
        """
        if not image_block.image_data:
            return {"error": "No image data"}
            
        page_text = " ".join([b.content_text for b in page_text_blocks])
        extended_text = " ".join([b.content_text for b in extended_text_blocks])
        
        # 1. Semantic Analysis (VLM)
        semantic_result = self.analyze(image_block.image_data, page_text, extended_text)
        
        # 2. Layout Analysis (Deterministic + AI)
        layout_analyzer = LayoutAnalyzer() # Should probably be init in __init__ for reuse if heavy
        layout_result = layout_analyzer.analyze(image_block.bbox_normalized)
        
        # 3. The Amplifier Strategy - APPLIED SEPARATELY FOR COMPARISON
        
        # Base Semantics
        semantic_score = semantic_result.get("relevance_score_page", 0)
        
        # Method 1: Deterministic Weighted Prominence
        prominence_score = layout_result.get("layout_score_prominence", 0.5)
        base_k_1 = 0.5
        amp_1 = base_k_1 + (1 - base_k_1) * prominence_score
        adj_score_1 = semantic_score * amp_1
        
        # Method 2: AI Contextual Intent
        intent_score = layout_result.get("layout_score_intent", 0.5)
        base_k_2 = 0.5
        amp_2 = base_k_2 + (1 - base_k_2) * intent_score
        adj_score_2 = semantic_score * amp_2
        
        # Add comparisons to result
        # IMPORTANT: Do not simply update() as it might overwrite keys.
        # We want to keep semantic 'reasoning' as the main one.
        for k, v in layout_result.items():
            if k not in semantic_result:
                semantic_result[k] = v
            else:
                # If collision (shouldn't happen now with renamed keys), prefix it
                semantic_result[f"layout_{k}"] = v
        
        semantic_result["method1_prominence_score"] = round(prominence_score, 2)
        semantic_result["method1_adjusted_score"] = round(adj_score_1, 2)
        
        semantic_result["method2_intent_score"] = round(intent_score, 2)
        semantic_result["method2_adjusted_score"] = round(adj_score_2, 2)

        # Legacy/Hybrid field (optional, maybe average?)
        # For now, let's say "Final Score" follows the AI Intent as it's smarter?
        # Or provide both. User wants to CHOOSE.
        
        return semantic_result
