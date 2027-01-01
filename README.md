# EcoAudit AI (Phases 1 and 2)

## Architecture
React/TypeScript (nginx) → FastAPI → PostgreSQL (document records), Qdrant (chunks), disk (files), Gemini.

## RAG pipeline
Parse (PDF tables, repeated header/footer removal) → section or semantic chunking → Gemini embeddings → Qdrant.
Query: rewrite → dense + BM25 → Reciprocal Rank Fusion → optional BGE rerank → Gemini answer.
Citations are built from stored metadata; facts citing unknown passages are dropped.

## Run
    cp .env.example .env      # set GEMINI_API_KEY and POSTGRES_PASSWORD
    docker compose up --build
UI http://localhost:3001, API docs http://localhost:8001/docs, PostgreSQL on host port 5433.

## Environment variables
See .env.example. CHUNK_STRATEGY (structure|semantic), QUERY_REWRITE, RERANK_ENABLED, CHUNK_SIZE, CHUNK_OVERLAP.

## API (/api/v1)
- GET /health, /health/ready, /system/info; POST /system/gemini-check
- POST /documents/upload; GET /documents, /documents/{id}; DELETE /documents/{id}
- GET /rag/search?q=&top_k=&category=&jurisdiction=&version=
- POST /rag/query: {question, top_k?, document_id?, category?, jurisdiction?, version?}
  returns status, facts, assumptions, missing_evidence, citations

## Test
    cd backend && pip install -r requirements.txt && python -m pytest
    python -m eval.run_eval          # add --live to use real Gemini (and reranker if enabled)
    cd ../frontend && npm ci && npm run build

## Known limitations
See PHASE2_COMPLETION_REPORT.md.

## Phase 4
Compliance records and risk history: see PHASE4_REPORT.md.

## Phase 6: frontend
Upgrade: back up the database, then `docker compose up --build -d` (migration 0008). Never use `down -v`.
First reviewer: `docker compose exec backend python -m app.create_user NAME reviewer`.
Self-registered accounts are read-only (viewer); a reviewer changes roles on the Organisation page.
Set ALLOW_REGISTRATION=false to disable registration. All data APIs now require sign-in.
