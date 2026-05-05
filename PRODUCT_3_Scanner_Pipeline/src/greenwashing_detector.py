from typing import Dict, Any, List
import os
import requests
import json
from src.image_analyzer import ImageRelationAnalyzer
from src.toc_extractor import TOCExtractor

class GreenwashingDetector:
    def __init__(self, model_name: str = "llama3"): # Llama 3 is good for text reasoning
        self.model_name = model_name
        base_url = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.api_url = f"{base_url}/api/generate"

    def detect(self, company_summary: str, toc_content: str, image_analyses: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Detect greenwashing based on the provided inputs using Ollama.
        """
        try:
            # Summarize image analysis findings
            img_summary = "\n".join([
                f"- Image {i+1}: {a.get('description', 'No desc')} (Relation: {a.get('relation_type')}, GW Flag: {a.get('greenwashing_flag')})" 
                for i, a in enumerate(image_analyses)
            ])

            prompt = f"""
            You are an expert in sustainability reporting and greenwashing detection.
            
            Company Summary:
            {company_summary}
            
            Report Table of Contents (TOC):
            {toc_content[:2000]}... (truncated)
            
            Image Analysis Summary:
            {img_summary}
            
            Task:
            Analyze the above information to detect potential greenwashing.
            1. Does the TOC suggest a comprehensive coverage of material issues relevant to the company's sector?
            2. Do the images support the text or are they used to create a misleading positive impression (greenwashing)?
            3. Assign a Greenwashing Risk Score from 0.0 (No Risk) to 1.0 (High Risk).
            
            Return your answer in JSON format with keys: "greenwashing_risk_score", "risk_level" (Low/Medium/High), "reasoning", "flagged_sections" (list of strings).
            """

            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                "format": "json"
            }
            
            response = requests.post(self.api_url, json=payload)
            response.raise_for_status()
            
            result = response.json()
            response_text = result.get("response", "{}")
            
            try:
                detection_result = json.loads(response_text)
            except json.JSONDecodeError:
                detection_result = {
                    "greenwashing_risk_score": 0.5,
                    "risk_level": "Unknown",
                    "reasoning": response_text,
                    "flagged_sections": [],
                    "raw_output": response_text
                }
                
            detection_result["model_used"] = self.model_name
            return detection_result

        except Exception as e:
            print(f"Error calling Ollama: {e}")
            return {
                "error": str(e),
                "mock": True
            }
