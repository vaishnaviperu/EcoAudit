import logging
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.api.routes import router
from app.api.documents import router as documents
from app.api.rag import router as rag
from app.api.audits import router as audits
from app.api.compliance import router as compliance
from app.api.workflow import router as workflow
from app.workflow.auth import router as auth
from app.api.admin import guard, router as admin
from app.core.config import get_settings

settings = get_settings()
logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = FastAPI(title=settings.app_name, version=settings.app_version)
app.add_middleware(CORSMiddleware,
                   allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["*"])
app.include_router(router)
app.include_router(documents, prefix="/api/v1", dependencies=[Depends(guard)])
app.include_router(rag, prefix="/api/v1", dependencies=[Depends(guard)])
app.include_router(audits, prefix="/api/v1", dependencies=[Depends(guard)])
app.include_router(compliance, prefix="/api/v1", dependencies=[Depends(guard)])
app.include_router(workflow, prefix="/api/v1")
app.include_router(auth, prefix="/api/v1")

@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logging.getLogger("app").exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)

app.include_router(admin, prefix="/api/v1")
