import { apiFetch } from "./api";
import { useCallback, useEffect, useState } from "react";

type Audit = {
  id: string;
  objective: string;
  jurisdiction: string;
  status: string;
  error: string;
  created_at: string | null;
  approval: { decision?: string; comment?: string } | null;
};

type Finding = {
  requirement_id: string;
  requirement: string;
  status: string;
  explanation: string;
  missing: string[];
  citations: {
    document_name?: string;
    page?: number | null;
    section?: string;
    text?: string;
  }[];
};

type Risk = {
  requirement_id: string;
  level: string;
  score: number | null;
  rationale: string;
  confidence?: string;
  uncertainties?: string[];
};

type Action = {
  requirement_id: string;
  action: string;
  priority: string;
  role: string;
  timeline_days: number;
  rationale: string;
};

type Detail = {
  requirements: unknown[];
  findings: Finding[];
  risks: Risk[];
  actions: Action[];
};

const field = "rounded border border-line bg-white px-3 py-2";
const button = "rounded px-4 py-2 font-semibold disabled:opacity-50";

async function api<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch("/api/v1" + url, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Request failed");
  }
  return data as T;
}

export default function Audits() {
  const [audits, setAudits] = useState<Audit[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [detail, setDetail] = useState<Detail>();
  const [objective, setObjective] = useState(
    "Assess the facility's environmental evidence and identify evidence gaps and potential compliance risks."
  );
  const [jurisdiction, setJurisdiction] = useState("India");
  const [comment, setComment] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api<Audit[]>("/audits");
      setAudits(data);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not load audits");
    }
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    setSelected(id);
    setDetail(undefined);
    try {
      const data = await api<Detail>("/audits/" + id + "/findings");
      setDetail(data);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not load audit findings");
    }
  }, []);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, 5000);
    return () => window.clearInterval(timer);
  }, [load]);

  async function startAudit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const created = await api<{ id: string }>("/audits/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ objective, jurisdiction }),
      });
      await load();
      await loadDetail(created.id);
      setMessage("Audit submitted. Its status will update as the agents run.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not start audit");
    } finally {
      setBusy(false);
    }
  }

  async function decide(decision: "approve" | "reject") {
    if (!selected) return;
    if (!window.confirm(
      decision === "approve"
        ? "Approve this audit result? This records a human approval."
        : "Reject this audit result?"
    )) return;

    setBusy(true);
    setMessage("");
    try {
      await api("/audits/" + selected + "/approval", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision, comment }),
      });
      setMessage("Decision submitted.");
      await load();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Decision failed");
    } finally {
      setBusy(false);
    }
  }

  const current = audits.find((a) => a.id === selected);

  return (
    <section className="mt-12 max-w-5xl">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Environmental audits</h2>
          <p className="mt-1 text-sm text-slate-600">
            Review evidence-based findings, risk assessments and suggested actions.
          </p>
        </div>
        <button onClick={load} className={button + " border border-line"}>
          Refresh audits
        </button>
      </div>

      <form onSubmit={startAudit} className="mt-6 rounded-lg border border-line bg-white p-4">
        <h3 className="font-semibold">Start a new audit</h3>
        <label className="mt-3 block text-sm font-medium" htmlFor="audit-objective">
          Audit objective
        </label>
        <textarea
          id="audit-objective"
          required
          minLength={10}
          maxLength={1000}
          value={objective}
          onChange={(e) => setObjective(e.target.value)}
          className={field + " mt-1 min-h-24 w-full"}
        />
        <label className="mt-3 block text-sm font-medium" htmlFor="audit-jurisdiction">
          Jurisdiction
        </label>
        <input
          id="audit-jurisdiction"
          value={jurisdiction}
          onChange={(e) => setJurisdiction(e.target.value)}
          className={field + " mt-1 w-full"}
        />
        <button disabled={busy} className={button + " mt-3 bg-forest text-white"}>
          {busy ? "Working..." : "Start audit"}
        </button>
      </form>

      {message && <p role="status" className="mt-3 text-sm text-slate-700">{message}</p>}

      <div className="mt-6 grid gap-5 lg:grid-cols-[minmax(240px,0.8fr)_minmax(0,2fr)]">
        <div>
          <h3 className="mb-2 font-semibold">Recent audits</h3>
          {audits.length === 0 && <p className="text-sm text-slate-500">No audits yet.</p>}
          <div className="space-y-2">
            {audits.map((audit) => (
              <button
                key={audit.id}
                onClick={() => loadDetail(audit.id)}
                className={
                  "block w-full rounded border p-3 text-left " +
                  (selected === audit.id ? "border-forest bg-white" : "border-line bg-white")
                }
              >
                <span className="block text-sm font-semibold">{audit.objective}</span>
                <span className="mt-1 block text-xs text-slate-500">
                  {audit.status} · {audit.jurisdiction || "Jurisdiction unspecified"}
                </span>
                <span className="mt-1 block break-all text-xs text-slate-400">{audit.id}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="min-w-0">
          {!selected && <p className="text-sm text-slate-500">Select an audit to review its results.</p>}
          {selected && !detail && <p className="text-sm text-slate-500">Loading audit results...</p>}
          {detail && current && (
            <div className="space-y-5">
              <div className="rounded-lg border border-line bg-white p-4">
                <h3 className="font-semibold">Audit review</h3>
                <p className="mt-1 text-sm">Status: <strong>{current.status}</strong></p>
                {current.error && <p className="mt-1 text-sm text-red-700">Error: {current.error}</p>}
                <p className="mt-2 text-xs text-slate-500">Audit ID: {current.id}</p>
                {current.approval && (
                  <p className="mt-2 text-sm">
                    Decision: {current.approval.decision}. {current.approval.comment}
                  </p>
                )}
              </div>

              <div className="rounded-lg border border-line bg-white p-4">
                <h3 className="font-semibold">Findings ({detail.findings.length})</h3>
                {detail.findings.map((f) => (
                  <article key={f.requirement_id} className="mt-4 border-t border-line pt-3">
                    <div className="flex flex-wrap justify-between gap-2">
                      <strong>{f.requirement_id}</strong>
                      <span className="rounded bg-slate-100 px-2 py-1 text-xs">{f.status}</span>
                    </div>
                    <p className="mt-2 text-sm font-medium">{f.requirement}</p>
                    <p className="mt-2 text-sm text-slate-700">{f.explanation}</p>
                    {f.missing?.length > 0 && (
                      <div className="mt-2 text-sm">
                        <strong>Missing evidence</strong>
                        <ul className="list-disc pl-5">
                          {f.missing.map((x, i) => <li key={i}>{x}</li>)}
                        </ul>
                      </div>
                    )}
                    {f.citations?.map((c, i) => (
                      <details key={i} className="mt-2 text-sm">
                        <summary className="cursor-pointer text-forest">
                          {c.document_name || "Source"}{c.page ? ` · page ${c.page}` : ""}
                        </summary>
                        <p className="mt-1 whitespace-pre-wrap text-slate-600">{c.text}</p>
                      </details>
                    ))}
                  </article>
                ))}
              </div>

              <div className="rounded-lg border border-line bg-white p-4">
                <h3 className="font-semibold">Risk assessments ({detail.risks.length})</h3>
                {detail.risks.map((r) => (
                  <article key={r.requirement_id} className="mt-3 border-t border-line pt-3 text-sm">
                    <strong>{r.requirement_id}: {r.level}</strong>
                    {r.score !== null && <span> · Score {r.score}/5</span>}
                    <p className="mt-1">{r.rationale}</p>
                    {r.uncertainties?.length ? (
                      <p className="mt-1 text-slate-500">Uncertainties: {r.uncertainties.join("; ")}</p>
                    ) : null}
                  </article>
                ))}
              </div>

              <div className="rounded-lg border border-line bg-white p-4">
                <h3 className="font-semibold">Recommended actions ({detail.actions.length})</h3>
                {detail.actions.map((a) => (
                  <article key={a.requirement_id} className="mt-3 border-t border-line pt-3 text-sm">
                    <strong>{a.requirement_id}: {a.action}</strong>
                    <p className="mt-1 text-slate-600">
                      {a.priority} priority · {a.role} · Suggested timeline: {a.timeline_days} days
                    </p>
                    <p className="mt-1">{a.rationale}</p>
                  </article>
                ))}
              </div>

              {current.status === "awaiting_approval" && (
                <div className="rounded-lg border border-line bg-white p-4">
                  <h3 className="font-semibold">Human review decision</h3>
                  <p className="mt-1 text-sm text-slate-600">
                    Review the findings and cited evidence before recording a decision.
                  </p>
                  <textarea
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    placeholder="Review comment (optional)"
                    className={field + " mt-3 min-h-20 w-full"}
                  />
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button disabled={busy} onClick={() => decide("approve")}
                      className={button + " bg-forest text-white"}>
                      Approve audit
                    </button>
                    <button disabled={busy} onClick={() => decide("reject")}
                      className={button + " border border-red-700 text-red-700"}>
                      Reject audit
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
