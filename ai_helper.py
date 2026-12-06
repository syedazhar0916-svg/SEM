import os
import json
import urllib.request

def call_llm(prompt: str, json_mode: bool = False) -> str:
    """
    Calls Gemini using the GEMINI_API_KEY configured in the environment.
    """
    gemini_api_key = os.getenv("GEMINI_API_KEY")

    if not gemini_api_key or gemini_api_key == "your_api_key_here":
        raise ValueError("GEMINI_API_KEY is not configured in the backend environment. Please add it to your .env file.")

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent?key={gemini_api_key}"
        headers = {
            "Content-Type": "application/json"
        }
        
        generation_config = {
            "temperature": 0.2
        }
        if json_mode:
            generation_config["responseMimeType"] = "application/json"
            
        data = {
            "contents": [{
                "parts": [{"text": prompt}]
            }],
            "generationConfig": generation_config
        }
        
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode("utf-8"),
            headers=headers,
            method="POST"
        )
        
        with urllib.request.urlopen(req, timeout=45) as response:
            res_data = json.loads(response.read().decode("utf-8"))
            return res_data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except urllib.error.HTTPError as e:
        error_msg = e.read().decode('utf-8', errors='ignore')
        if e.code == 403:
            raise RuntimeError("Gemini API Key is forbidden or rate limited. Please check your Google AI Studio console.")
        raise RuntimeError(f"Gemini API HTTP error: {e.code} - {error_msg}")
    except Exception as e:
        raise RuntimeError(f"Gemini API call failed: {e}")

