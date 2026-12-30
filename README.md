# EcoAudit AI: Phase 1 (foundation)

## Run with Docker
    cp .env.example .env      # set GEMINI_API_KEY and POSTGRES_PASSWORD (letters/digits)
    docker compose up --build
App: http://localhost:3000  API docs: http://localhost:8000/docs

## Run locally (Python 3.12, Node 22)
In .env, make the password in DATABASE_URL match POSTGRES_PASSWORD.

    docker compose up -d postgres qdrant
    cd backend && python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    uvicorn app.main:app --reload
    # second terminal
    cd frontend && npm ci && npm run dev      # http://localhost:5173

## Test
    cd backend && python -m pytest
    cd frontend && npm run build

## API (/api/v1)
GET /health, GET /health/ready, GET /system/info, POST /system/gemini-check

## Layout
- backend/app: main.py, api/routes.py, core/config.py, db/session.py, services/{gemini,qdrant}.py
- frontend/src: App.tsx (sidebar and status dashboard), main.tsx

## Development log
Done: Phase 1. Tested: 6 pytest tests pass (service checks are mocked), frontend type-check and build pass.
Not tested: Docker Compose, live PostgreSQL, Qdrant and Gemini.
Known limits: no authentication yet (gemini-check is open and uses quota; ports are bound to localhost). No tables or migrations yet.
Next: Phase 2, ingestion, chunking, embeddings, hybrid retrieval, reranking, citations.
