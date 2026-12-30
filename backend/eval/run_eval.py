"""python -m eval.run_eval [--live]  (default is offline: hashed bag-of-words stands in for Gemini)"""
import hashlib, json, re, sys, uuid
from pathlib import Path
from qdrant_client import QdrantClient
from app.core.config import get_settings
from app.rag import store

def hashed(texts, task=""):
    vectors = []
    for text in texts:
        v = [0.0] * 256
        for word in re.findall(r"\w+", text.lower()):
            v[int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1
        vectors.append(v)
    return vectors

live, s = "--live" in sys.argv, get_settings()
s.collection, s.rerank_enabled = "eval", s.rerank_enabled and live
if not live:
    s.embedding_dim, store.embed = 256, hashed
memory = QdrantClient(":memory:")
store.get_qdrant = lambda: memory
data = json.loads((Path(__file__).parent / "dataset.json").read_text())
for name, text in data["documents"].items():
    store.index({"document_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "name": name},
                [{"text": text, "page": None, "section": ""}])
recall = precision = mrr = 0.0
for item in data["queries"]:
    found = [h["name"] for h in store.search(item["q"], 5)]
    good = [i for i, n in enumerate(found, 1) if n in item["relevant"]]
    recall += len(good) / len(item["relevant"])
    precision += len(good) / 5
    mrr += 1 / good[0] if good else 0
n = len(data["queries"])
print(f"mode={'live' if live else 'offline-lexical'} rerank={s.rerank_enabled} queries={n} "
      f"Recall@5={recall / n:.3f} Precision@5={precision / n:.3f} MRR={mrr / n:.3f}")
