import logging
from contextlib import contextmanager
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from app.agents.graph import build
from app.compliance.records import save
from app.core.config import get_settings
from app.db import session
from app.db.models import AuditRun

memory = InMemorySaver()  # non-PostgreSQL databases (tests) only

@contextmanager
def checkpointer():
    url = get_settings().database_url
    if not url.startswith("postgresql"):
        yield memory
        return
    from langgraph.checkpoint.postgres import PostgresSaver
    with PostgresSaver.from_conn_string(url.replace("+psycopg", "")) as saver:
        saver.setup()
        yield saver

def run(audit_id, mode="start", decision=None):
    config = {"configurable": {"thread_id": audit_id}, "max_concurrency": 2}
    with session.SessionLocal() as db:
        audit = db.get(AuditRun, audit_id)
        audit.status, audit.error = "running", ""
        db.commit()
        try:
            with checkpointer() as saver:
                graph = build(saver)
                payload = {
                    "audit_id": audit.id,
                    "owner_id": audit.owner_id,
                    "organisation_id": audit.organisation_id,
                    "objective": audit.objective,
                    "jurisdiction": audit.jurisdiction,
                }
                if mode == "resume":
                    payload = Command(resume=decision)
                elif mode == "retry" and graph.get_state(config).next:
                    payload = None  # continue from the last checkpoint
                graph.invoke(payload, config)
                snapshot = graph.get_state(config)
            audit.result = dict(snapshot.values)
            save(db, audit)
            if snapshot.next:
                audit.status = "awaiting_approval"
            else:
                audit.status = "approved" if audit.result["approval"]["decision"] == "approve" else "rejected"
        except Exception as exc:
            logging.getLogger(__name__).exception("Audit %s failed", audit_id)
            audit.status, audit.error = "failed", type(exc).__name__
        db.commit()
