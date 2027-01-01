import logging, re, time, uuid
from functools import lru_cache
from google import genai
from google.genai import errors, types
from qdrant_client import models as q
from rank_bm25 import BM25Okapi
from app.core.config import get_settings
from app.services.qdrant import get_qdrant


def embed(texts, task="RETRIEVAL_DOCUMENT"):
    s = get_settings()
    key = s.gemini_api_key.get_secret_value()

    if not key:
        raise ValueError("GEMINI_API_KEY is not set")

    vectors = []
    config = types.EmbedContentConfig(
        task_type=task,
        output_dimensionality=s.embedding_dim
    )

    with genai.Client(api_key=key) as client:
        for i in range(0, len(texts), s.embedding_batch):
            batch = texts[i:i + s.embedding_batch]

            for attempt in range(6):
                try:
                    res = client.models.embed_content(
                        model=s.embedding_model,
                        contents=batch,
                        config=config
                    )
                    break

                except errors.APIError as exc:
                    if exc.code not in (429, 500, 503) or attempt == 5:
                        raise

                    # Exponential backoff with a longer initial delay.
                    wait_seconds = min(60 * (2 ** attempt), 300)

                    logging.getLogger(__name__).warning(
                        "Embedding request failed (%s). "
                        "Retrying batch %s after %s seconds.",
                        exc.code, i // s.embedding_batch, wait_seconds
                    )

                    time.sleep(wait_seconds)

            vectors.extend(e.values for e in res.embeddings)

            # Small pause between successful batches.
            if i + s.embedding_batch < len(texts):
                time.sleep(2)

    if len(vectors) != len(texts) or any(
        len(v) != s.embedding_dim for v in vectors
    ):
        raise ValueError("Embedding count or dimension mismatch")

    return vectors


def _collection():
    s, db = get_settings(), get_qdrant()
    if not db.collection_exists(s.collection):
        db.create_collection(s.collection, vectors_config=q.VectorParams(
            size=s.embedding_dim, distance=q.Distance.COSINE))
    elif db.get_collection(s.collection).config.params.vectors.size != s.embedding_dim:
        raise ValueError("Collection dimension differs from EMBEDDING_DIM; re-index into a new collection")
    return db, s.collection

def _filter(**values):
    return q.Filter(must=[q.FieldCondition(key=k, match=q.MatchValue(value=v))
                          for k, v in values.items() if v])

def index(meta, chunks):
    if not meta.get("organisation_id"):
        raise ValueError("Document organisation_id is required for indexing")

    vectors = embed([c["text"] for c in chunks])
    db, name = _collection()
    db.upsert(name, [q.PointStruct(
        id=str(uuid.uuid5(uuid.UUID(meta["document_id"]), str(i))),
        vector=v, payload={**meta, **c}) for i, (c, v) in enumerate(zip(chunks, vectors))])


def remove(document_id, organisation_id):
    if not organisation_id:
        raise ValueError("organisation_id is required for deletion")

    db, name = _collection()
    db.delete(
        name,
        q.FilterSelector(
            filter=_filter(
                document_id=document_id,
                organisation_id=organisation_id,
            )
        ),
    )

@lru_cache
def reranker():
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    return TextCrossEncoder(get_settings().reranker_model)

def search(query, top_k=5, expansions=(), **filters):
    db, name = _collection()
    flt = _filter(**filters)
    corpus, offset = [], None
    while True:  # BM25 is rebuilt per query: fine for small knowledge bases
        points, offset = db.scroll(name, scroll_filter=flt, limit=500, offset=offset)
        corpus += points
        if offset is None:
            break
    if not corpus:
        return []
    queries = [query, *expansions]
    tokens = [re.findall(r"\w+", p.payload["text"].lower()) for p in corpus]
    bm25 = BM25Okapi(tokens)
    rankings = []
    for text, vector in zip(queries, embed(queries, "RETRIEVAL_QUERY")):
        rankings.append(db.query_points(name, query=vector, query_filter=flt, limit=20).points)
        terms = re.findall(r"\w+", text.lower())
        scores = bm25.get_scores(terms)
        rankings.append([corpus[i] for i in sorted(range(len(corpus)), key=lambda i: -scores[i])
                         if set(terms) & set(tokens[i])][:20])
    fused, payloads = {}, {}
    for ranking in rankings:
        for rank, p in enumerate(ranking, 1):
            fused[p.id] = fused.get(p.id, 0) + 1 / (60 + rank)
            payloads[p.id] = p.payload
    hits = [{**payloads[i], "score": s} for i, s in sorted(fused.items(), key=lambda x: -x[1])][:20]
    if get_settings().rerank_enabled and hits:
        try:
            for h, score in zip(hits, list(reranker().rerank(query, [h["text"] for h in hits]))):
                h["score"] = float(score)
            hits.sort(key=lambda h: -h["score"])
        except Exception:
            logging.getLogger(__name__).exception("Reranker failed; using fused order")
    return hits[:top_k]
