"""python -m eval.run_scenarios   (uses real Gemini; retrieval is replaced by the scenario text)"""
import json
from pathlib import Path
from app.agents import graph
from app.rag import store

SCENARIOS = json.loads((Path(__file__).parent / "scenarios.json").read_text())

def run(case):
    def search(query, top_k=5, category="", **filters):
        text = {"regulation": case["rule"], "evidence": case["evidence"]}.get(category)
        return [{"document_id": category, "document_name": f"{case['domain']}-{category}.md",
                 "page": None, "section": "", "text": text}] if text else []
    original, store.search = store.search, search
    try:
        state = {"audit_id": "eval", "owner_id": "local", "jurisdiction": "", "topics": [case["domain"]],
                 "objective": f"Assess this obligation, which applies to the facility: {case['rule']}"}
        state.update(graph.researcher(state))
        state["evidence"] = [e for r in state["requirements"]
                             for e in graph.evidence_analyst({**state, "requirement": r})["evidence"]]
        state.update(graph.applicability_assessor(state))
        return graph.auditor(state)["findings"]
    finally:
        store.search = original

if __name__ == "__main__":
    passed = 0
    for case in SCENARIOS:
        got = [f["status"] for f in run(case)]
        ok = got == [case["expected"]]
        passed += ok
        print(f"{case['domain']}: expected={case['expected']} got={got} {'PASS' if ok else 'FAIL'}")
    print(f"{passed}/{len(SCENARIOS)} matched")
