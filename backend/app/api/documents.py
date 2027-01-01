import hashlib, logging, uuid
from datetime import date
from pathlib import Path
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.db import session
from app.db.models import Document
from app.workflow.auth import current_organisation
from app.rag import ingest, store

router = APIRouter()
log = logging.getLogger(__name__)
OWNER = "local"  # replaced by the signed-in organisation in Phase 4
TYPES = {".pdf", ".docx", ".csv", ".md"}

def path_for(doc):
    return Path(get_settings().upload_dir) / (doc.id + Path(doc.filename).suffix.lower())

def out(d):
    return {k: getattr(d, k) for k in ("id", "filename", "category", "jurisdiction",
                                       "version", "effective_date", "provenance", "status",
                                       "chunks", "error", "created_at")}

def find(db, doc_id, organisation_id):
    doc = db.scalar(
        select(Document).where(
            Document.id == doc_id,
            Document.organisation_id == organisation_id,
        )
    )
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc

def process(doc_id):
    s = get_settings()
    with session.SessionLocal() as db:
        doc = db.get(Document, doc_id)
        doc.status = "processing"
        db.commit()
        try:
            chunks = ingest.chunk(ingest.parse(path_for(doc)), s.chunk_size, s.chunk_overlap,
                                  store.embed if s.chunk_strategy == "semantic" else None, s.semantic_threshold)
            if not chunks:
                raise ValueError("No extractable text (scanned files need OCR)")
            store.index({"document_id": doc.id, "document_name": doc.filename,
                         "owner_id": doc.owner_id,
                         "organisation_id": doc.organisation_id,
                         "category": doc.category, "jurisdiction": doc.jurisdiction,
                         "version": doc.version, "effective_date": doc.effective_date,
                         "provenance": doc.provenance}, chunks)
            doc.status, doc.chunks = "completed", len(chunks)
        except Exception as exc:
            log.exception("Processing failed for %s", doc_id)
            doc.status = "failed"
            doc.error = str(exc) if isinstance(exc, ValueError) else f"{type(exc).__name__}; see server logs"
        db.commit()

@router.post("/documents/upload", status_code=202)
def upload(tasks: BackgroundTasks, file: UploadFile = File(...),
           category: str = Form("evidence", max_length=30), jurisdiction: str = Form("", max_length=100),
           version: str = Form("", max_length=50),
           effective_date: date | None = Form(None),
           provenance: str = Form("user_submitted", max_length=30),
           membership=Depends(current_organisation),
           db: Session = Depends(session.get_db)):
    if provenance not in {"user_submitted", "synthetic_test"}:
        raise HTTPException(422, "Unsupported evidence provenance")
    name = Path(file.filename or "").name[-255:]
    if Path(name).suffix.lower() not in TYPES:
        raise HTTPException(415, "Upload a PDF, DOCX, CSV or Markdown file")
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if not data or len(data) > limit:
        raise HTTPException(413, "File is empty or too large")
    digest = hashlib.sha256(data).hexdigest()
    old = db.scalar(
        select(Document).where(
            Document.organisation_id == membership.organisation_id,
            Document.sha256 == digest,
        )
    )
    if old and old.status != "failed":
        raise HTTPException(409, f"Already uploaded as {old.filename}")
    if old:
        delete(old.id, membership, db)
    doc = Document(
                   id=str(uuid.uuid4()),
                   owner_id=OWNER,
                   organisation_id=membership.organisation_id,
                   filename=name,
                   sha256=digest,
                   category=category, jurisdiction=jurisdiction, version=version,
                   effective_date=effective_date.isoformat() if effective_date else "",
                   provenance=provenance)
    path_for(doc).parent.mkdir(parents=True, exist_ok=True)
    path_for(doc).write_bytes(data)
    db.add(doc)
    db.commit()
    tasks.add_task(process, doc.id)
    return out(doc)

@router.get("/documents")
def list_documents(
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    rows = db.scalars(
        select(Document)
        .where(Document.organisation_id == membership.organisation_id)
        .order_by(Document.created_at.desc())
    )
    return [out(d) for d in rows]

@router.get("/documents/{doc_id}")
def get_document(
    doc_id: str,
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    return out(find(db, doc_id, membership.organisation_id))

@router.delete("/documents/{doc_id}", status_code=204)
def delete(
    doc_id: str,
    membership=Depends(current_organisation),
    db: Session = Depends(session.get_db),
):
    doc = find(db, doc_id, membership.organisation_id)
    if doc.status == "processing":
        raise HTTPException(409, "Wait for processing to finish")
    store.remove(doc.id, doc.organisation_id)
    path_for(doc).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()

@router.get("/rag/search")
def search(
    q: str = Query(min_length=2, max_length=500),
    top_k: int = Query(5, ge=1, le=20),
    category: str = "",
    jurisdiction: str = "",
    version: str = "",
    membership=Depends(current_organisation),
):
    try:
        return store.search(
            q,
            top_k,
            organisation_id=membership.organisation_id,
            category=category,
            jurisdiction=jurisdiction,
            version=version,
        )
    except ValueError as exc:
        raise HTTPException(503, str(exc))
