import logging
from fastapi import APIRouter, Depends, HTTPException
from google.genai import errors
from pydantic import BaseModel, Field
from app.workflow.auth import current_organisation
from app.rag import answer, store

router = APIRouter()

class Query(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(5, ge=1, le=10)
    document_id: str = ""
    category: str = ""
    jurisdiction: str = ""
    version: str = ""

@router.post("/rag/query")
def query(body: Query, membership=Depends(current_organisation)):
    try:
        hits = store.search(
            body.question,
            body.top_k,
            answer.rewrite(body.question),
            organisation_id=membership.organisation_id,
            **body.model_dump(exclude={"question", "top_k"}),
        )
        return answer.answer(body.question, hits)
    except errors.APIError as exc:
        raise HTTPException(429 if exc.code == 429 else 502, "Gemini request failed. Check quota and model name.")
    except ValueError:
        logging.getLogger(__name__).exception("RAG query failed")
        raise HTTPException(503, "Could not produce an answer. Check the Gemini settings and server logs.")
