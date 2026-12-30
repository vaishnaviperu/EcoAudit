# Phase 2 completion report

## Implemented
PDF table rows with column names, repeated header/footer removal, lone heading/question merging, optional semantic
chunking, query rewriting, POST /rag/query with validated citations, reranker fallback, question UI, evaluation script.

## Files
New: app/rag/answer.py, app/api/rag.py, tests/test_phase2.py, eval/{dataset.json,run_eval.py}, frontend/src/Ask.tsx.
Modified: rag/{ingest,store}.py, api/documents.py, core/config.py, main.py, App.tsx, tsconfig.json,
.env.example, .gitignore, README.md. No database schema change, so no new migration. Compose file unchanged.

## Tests run
- pytest: 17 passed (mocked Gemini, in-memory Qdrant, SQLite)
- Frontend type-check and production build: passed
- Compose file: YAML parses only. Docker was not available, so no startup test.
- Linting: none configured.
- Not run: real Gemini, reranker, PostgreSQL, Qdrant server.

## Evaluation (offline lexical baseline, rerank off)
8 synthetic one-chunk documents, 7 queries. Recall@5 1.000, Precision@5 0.229 (the maximum possible here), MRR 0.683.
Hashed word vectors replace Gemini and recall@5 over 8 documents is easy, so this checks the pipeline, not quality.
Answer faithfulness was not measured.

## Manual check
1. Start with Docker, upload a PDF with a table, confirm status "completed".
2. Ask about a value in the table; open the citation and compare page and text with the PDF.
3. Ask about something absent; expect "Not enough evidence".
4. Delete the document and ask again.

## Known limitations
- Citation checks confirm the passage exists, not that it supports the statement. Human review is required.
- No OCR, login, update endpoint or live integration tests. Complex or multi-page tables may extract poorly.
- BM25 rebuilds for every query. A restart during processing leaves status "processing".
- Re-upload existing documents (delete first) to apply the new chunking.
