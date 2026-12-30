from google import genai
from google.genai import types
from app.core.config import get_settings

class GeminiNotConfigured(Exception):
    pass

def check_gemini() -> str:
    s = get_settings()
    key = s.gemini_api_key.get_secret_value()
    if not key:
        raise GeminiNotConfigured
    options = types.HttpOptions(timeout=s.timeout_seconds * 1000)
    with genai.Client(api_key=key, http_options=options) as client:
        reply = client.models.generate_content(model=s.gemini_model, contents="Reply with OK")
    return (reply.text or "").strip()
