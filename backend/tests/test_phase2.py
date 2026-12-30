import fitz, pytest
from fastapi.testclient import TestClient
from app.core.config import get_settings
from app.main import app
from app.rag import answer, ingest, store

HIT = {"document_id": "d", "document_name": "a.pdf", "page": 2, "section": "Water", "text": "pH was 7.2"}

def test_no_repeated_headers_and_table_values(tmp_path):
    pdf = fitz.open()
    for n in range(1, 4):
        page = pdf.new_page()
        page.insert_text((72, 40), "ACME Confidential")
        page.insert_text((72, 100), f"Reading {n} was recorded.")
        page.insert_text((72, 800), f"Page {n} of 3")
    for x in (72, 200, 328):
        page.draw_line((x, 200), (x, 260))
    for y in (200, 230, 260):
        page.draw_line((72, y), (328, y))
    for x, y, t in ((80, 220, "Site"), (208, 220, "Litres"), (80, 250, "A"), (208, 250, "450")):
        page.insert_text((x, y), t)
    pdf.save(tmp_path / "a.pdf")
    text = "\n".join(b[2] for b in ingest.parse(tmp_path / "a.pdf"))
    assert "Confidential" not in text and "Page 2" not in text
    assert "Reading 2" in text and "Site: A; Litres: 450" in text

def test_no_question_only_chunk():
    chunks = ingest.chunk([(1, "", "Is waste logged?"), (1, "", "Yes, weekly.")], 100, 10)
    assert [c["text"] for c in chunks] == ["Is waste logged?\nYes, weekly."]

def test_semantic_split():
    text = " ".join(["Water " * 40 + "."] * 2 + ["Noise " * 40 + "."] * 2)
    vec = lambda parts: [[1, 0] if "Water" in p else [0, 1] for p in parts]
    assert len(ingest.chunk([(1, "", text)], 2000, 0, vec)) == 2

def test_rewrite_fails_safe(monkeypatch):
    def boom(*a):
        raise RuntimeError
    monkeypatch.setattr(answer, "generate", boom)
    assert answer.rewrite("water?") == []

@pytest.mark.parametrize("sources,status,cited", [([1], "answered", 1), ([9], "insufficient_evidence", 0)])
def test_citations_validated(monkeypatch, sources, status, cited):
    draft = answer.Draft(status="answered", facts=[answer.Fact(statement="pH 7.2", sources=sources)],
                         assumptions=[], missing_evidence=[])
    monkeypatch.setattr(answer, "generate", lambda *a: draft)
    result = answer.answer("pH?", [HIT])
    assert result["status"] == status and len(result["citations"]) == cited

def test_query_endpoint_without_evidence(monkeypatch):
    monkeypatch.setattr(get_settings(), "query_rewrite", False)
    monkeypatch.setattr(store, "search", lambda *a, **k: [])
    r = TestClient(app).post("/api/v1/rag/query", json={"question": "any permit?"})
    assert r.json()["status"] == "insufficient_evidence"

def test_malformed_pdf_raises(tmp_path):
    (tmp_path / "bad.pdf").write_bytes(b"not a pdf")
    with pytest.raises(Exception):
        ingest.parse(tmp_path / "bad.pdf")
