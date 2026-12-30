import fitz, pytest
from docx import Document as Docx
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings
from app.db import session
from app.db.models import Base
from app.main import app
from app.rag import ingest, store

def test_parsers_keep_location(tmp_path):
    pdf = fitz.open()
    for text in ("Section 1 Water\nDischarge log.", "Section 2 Waste\nStorage log."):
        pdf.new_page().insert_text((72, 72), text)
    pdf.save(tmp_path / "a.pdf")
    assert [b[0] for b in ingest.parse(tmp_path / "a.pdf")] == [1, 2]
    d = Docx(); d.add_heading("Energy"); d.add_paragraph("Meter readings")
    d.add_table(1, 2).cell(0, 0).text = "kWh"; d.save(tmp_path / "a.docx")
    block = ingest.parse(tmp_path / "a.docx")[0]
    assert block[1] == "Energy" and "kWh" in block[2]
    (tmp_path / "a.csv").write_text("site,litres\nA,10\n")
    assert "litres: 10" in ingest.parse(tmp_path / "a.csv")[0][2]

def test_chunk_size_and_metadata():
    chunks = ingest.chunk([(3, "S", "word. " * 100)], 100, 20)
    assert len(chunks) > 1 and all(len(c["text"]) <= 100 and c["page"] == 3 for c in chunks)

def test_upload_search_delete(tmp_path, monkeypatch):
    s = get_settings()
    for k, v in {"upload_dir": str(tmp_path), "rerank_enabled": False, "embedding_dim": 2}.items():
        monkeypatch.setattr(s, k, v)
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(session, "SessionLocal", sessionmaker(engine, expire_on_commit=False))
    memory = QdrantClient(":memory:")
    monkeypatch.setattr(store, "get_qdrant", lambda: memory)
    monkeypatch.setattr(store, "embed", lambda texts, task="": [[1.0, 0.0] for _ in texts])
    client = TestClient(app)
    send = lambda: client.post("/api/v1/documents/upload",
                               files={"file": ("p.md", b"# Water\nDischarge is logged daily.")})
    doc = send().json()
    assert client.get(f"/api/v1/documents/{doc['id']}").json()["status"] == "completed"
    assert send().status_code == 409
    hit = client.get("/api/v1/rag/search?q=discharge").json()[0]
    assert (hit["document_id"], hit["section"], hit["page"]) == (doc["id"], "Water", None)
    assert client.get("/api/v1/rag/search?q=discharge&jurisdiction=X").json() == []
    assert client.delete(f"/api/v1/documents/{doc['id']}").status_code == 204
    assert client.get("/api/v1/rag/search?q=discharge").json() == []
    assert not list(tmp_path.glob("*.md"))
    assert client.post("/api/v1/documents/upload", files={"file": ("x.exe", b"1")}).status_code == 415
