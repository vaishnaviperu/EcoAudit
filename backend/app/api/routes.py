import logging
from fastapi import APIRouter, Depends, HTTPException, Response
from app.api.admin import guard
from app.core.config import get_settings
from app.db import session
from app.services import gemini, qdrant

router = APIRouter(prefix="/api/v1")
log = logging.getLogger(__name__)

@router.get("/health")
def health():
    return {"status": "ok"}

@router.get("/health/ready")
def ready(response: Response):
    checks = {}
    for name, check in (("database", session.check_database), ("qdrant", qdrant.check_qdrant)):
        try:
            check()
            checks[name] = "up"
        except Exception as exc:
            log.warning("%s check failed: %s", name, type(exc).__name__)
            checks[name] = "down"
    ok = all(v == "up" for v in checks.values())
    response.status_code = 200 if ok else 503
    return {"status": "ready" if ok else "degraded", "checks": checks}

@router.get("/system/info")
def info():
    s = get_settings()
    return {"name": s.app_name, "version": s.app_version, "environment": s.environment,
            "gemini_model": s.gemini_model,
            "gemini_configured": bool(s.gemini_api_key.get_secret_value())}

@router.post("/system/gemini-check", dependencies=[Depends(guard)])
def gemini_check():
    try:
        return {"status": "ok", "reply": gemini.check_gemini()}
    except gemini.GeminiNotConfigured:
        raise HTTPException(503, "Set GEMINI_API_KEY in .env, then restart the backend.")
    except Exception as exc:
        log.warning("Gemini check failed: %s", type(exc).__name__)
        raise HTTPException(502, "Gemini request failed. Check the key, model name and quota.")
