import { apiFetch } from "./api";
import { FormEvent, useCallback, useEffect, useState } from "react";

const DOMAINS = ["waste", "water", "air", "energy", "reporting", "other"];
const STATUSES: Record<string, string> = {
  supported: "Evidence sufficient", potential_gap: "Potential compliance gap",
  non_compliance_indicator: "Non-compliance indicator", insufficient_evidence: "Insufficient evidence",
  not_applicable: "Not applicable",
};
const FACTORS = ["severity", "likelihood", "environmental_impact", "urgency"];
const LEVELS = ["high", "medium", "low", "undetermined"];

type Source = { document_name?: string; page?: number | null; section?: string; jurisdiction?: string; version?: string; effective_date?: string; text?: string };
type Finding = { id: number; ref: string; domain: string; status: string; requirement: string; explanation: string; missing: string[]; source: Source; evidence: Source[] };
type Risk = { id: number; origin: string; factors: Record<string, number | null>; score: number | null; level: string; rationale: string; created_at: string };
type Detail = Finding & { risk_history: Risk[] };
type Summary = { total: number; risk_assessed: number; risk_levels: Record<string, number>; cells: { domain: string; status: string; count: number }[] };
type Audit = { id: string; objective: string };

async function api<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await apiFetch("/api/v1" + url, init);
  if (!r.ok) throw new Error(`Request failed (${r.status}). Check that the backend is running, then retry.`);
  return r.json();
}
const field = "rounded border border-line bg-white px-3 py-2";

function Citation({ s }: { s: Source }) {
  return (
    <div className="mt-2 border-l-4 border-forest pl-3">
      <p className="font-semibold">{s.document_name ?? "Unnamed document"}{s.page ? `, page ${s.page}` : ""}{s.section ? `, ${s.section}` : ""}</p>
      <p className="text-sm text-slate-500">Jurisdiction: {s.jurisdiction || "not recorded"} · Version: {s.version || "not recorded"} · Effective: {s.effective_date || "not recorded"}</p>
      <p className="whitespace-pre-wrap">{s.text}</p>
    </div>
  );
}

function RiskCard({ risk }: { risk: Risk }) {
  return (
    <li className="border-b border-line py-3">
      <p className="font-semibold capitalize">{risk.level}{risk.score != null && `, score ${risk.score}`} <span className="font-normal text-slate-500">({risk.origin}, {new Date(risk.created_at).toLocaleString()})</span></p>
      {FACTORS.map((k) => (
        <div key={k} className="flex items-center gap-2 text-sm">
          <span className="w-44 capitalize">{k.replace("_", " ")}</span>
          <span className="h-2 w-40 bg-line"><span className="block h-2 bg-forest" style={{ width: `${(risk.factors[k] ?? 0) * 20}%` }} /></span>
          <span>{risk.factors[k] != null ? `${risk.factors[k]}/5` : "not rated"}</span>
        </div>
      ))}
      <p className="mt-1">{risk.rationale}</p>
    </li>
  );
}

export default function Compliance() {
  const [audits, setAudits] = useState<Audit[]>([]);
  const [audit, setAudit] = useState("");
  const [domain, setDomain] = useState("");
  const [status, setStatus] = useState("");
  const [data, setData] = useState<{ summary: Summary; rows: Finding[] }>();
  const [detail, setDetail] = useState<Detail>();
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => { api<Audit[]>("/audits").then(setAudits).catch((e) => setError(e.message)); }, [reload]);
  useEffect(() => {
    let current = true; // ignore responses for filters that have since changed
    setData(undefined); setError("");
    Promise.all([
      api<Summary>("/compliance/summary?" + new URLSearchParams({ audit_id: audit })),
      api<Finding[]>("/compliance/findings?" + new URLSearchParams({ audit_id: audit, domain, status })),
    ]).then(([summary, rows]) => current && setData({ summary, rows }))
      .catch((e) => current && setError(e.message));
    return () => { current = false; };
  }, [audit, domain, status, reload]);

  const open = useCallback((id: number) => {
    setError("");
    api<Detail>(`/compliance/findings/${id}`).then(setDetail).catch((e) => setError(e.message));
  }, []);

  async function addRisk(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const body = JSON.stringify(Object.fromEntries(new FormData(form)));
    try {
      await api(`/compliance/findings/${detail!.id}/risk`, { method: "POST", headers: { "Content-Type": "application/json" }, body });
      form.reset();
      open(detail!.id);
      setReload((n) => n + 1);
    } catch (err) {
      setError((err as Error).message);
    }
  }
  const count = (d: string, s: string) => data!.summary.cells.find((c) => c.domain === d && c.status === s)?.count ?? 0;

  return (
    <section>
      <h1 className="text-3xl font-semibold">Compliance</h1>
      <p className="mt-1 text-slate-600">Evidence assessments for human review, not legal determinations.</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <select aria-label="Audit" className={field + " max-w-xs"} value={audit} onChange={(e) => setAudit(e.target.value)}>
          <option value="">All audits (repeat audits count again)</option>
          {audits.map((a) => <option key={a.id} value={a.id}>{a.objective}</option>)}
        </select>
        <select aria-label="Domain" className={field + " capitalize"} value={domain} onChange={(e) => setDomain(e.target.value)}>
          <option value="">All domains</option>
          {DOMAINS.map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
        <select aria-label="Classification" className={field} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All classifications</option>
          {Object.entries(STATUSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button className={field} onClick={() => setReload((n) => n + 1)}>Refresh</button>
      </div>
      {error && <p role="alert" className="mt-4 text-red-700">{error}</p>}
      {!data && !error && <p role="status" className="mt-4">Loading findings</p>}
      {data && data.summary.total === 0 && <p className="mt-6">No findings yet. Run an audit from the <a className="underline" href="#dashboard">Dashboard</a>.</p>}
      {data && data.summary.total > 0 && (
        <>
          <div className="mt-6 overflow-x-auto">
            <table className="w-full text-left">
              <thead><tr><th>Domain</th>{Object.values(STATUSES).map((v) => <th key={v} className="px-2 text-sm">{v}</th>)}</tr></thead>
              <tbody>
                {DOMAINS.map((d) => (
                  <tr key={d} className="border-t border-line">
                    <td className="py-2 capitalize">{d}</td>
                    {Object.keys(STATUSES).map((s) => <td key={s} className="px-2"><button className="underline" aria-label={`${d}, ${STATUSES[s]}: ${count(d, s)}`} onClick={() => { setDomain(d); setStatus(s); }}>{count(d, s)}</button></td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h2 className="mt-6 text-xl font-semibold">Latest risk level</h2>
          <p className="text-sm text-slate-500">Based on {data.summary.risk_assessed} findings with a recorded risk assessment.</p>
          {LEVELS.map((l) => (
            <div key={l} className="flex items-center gap-2">
              <span className="w-32 capitalize">{l}</span>
              <span className="h-3 w-56 bg-line"><span className="block h-3 bg-navy" style={{ width: `${(100 * (data.summary.risk_levels[l] ?? 0)) / Math.max(data.summary.risk_assessed, 1)}%` }} /></span>
              <span>{data.summary.risk_levels[l] ?? 0}</span>
            </div>
          ))}
          <h2 className="mt-6 text-xl font-semibold">Findings</h2>
          {data.rows.length === 0 && <p>No findings match these filters.</p>}
          {data.rows.length === 200 && <p className="text-sm">Showing the newest 200. Filter to narrow.</p>}
          <ul className="divide-y divide-line">
            {data.rows.map((f) => (
              <li key={f.id}>
                <button className="w-full py-2 text-left hover:bg-white" onClick={() => open(f.id)}>
                  <span className="font-semibold">{STATUSES[f.status]}</span> <span className="capitalize text-slate-500">{f.domain}, {f.ref}</span>
                  <span className="block">{f.requirement}</span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {detail && (
        <div role="dialog" aria-label="Finding details" className="fixed inset-y-0 right-0 w-full max-w-xl overflow-y-auto border-l border-line bg-paper p-6 shadow-xl">
          <button className={field} onClick={() => setDetail(undefined)}>Close</button>
          {error && <p role="alert" className="mt-3 text-red-700">{error}</p>}
          <h2 className="mt-4 text-xl font-semibold">{STATUSES[detail.status]}</h2>
          <p className="mt-2 font-semibold">{detail.requirement}</p>
          <p className="mt-2">{detail.explanation}</p>
          {detail.missing.length > 0 && <><h3 className="mt-4 font-semibold">Missing evidence</h3><ul className="list-disc pl-5">{detail.missing.map((m, i) => <li key={i}>{m}</li>)}</ul></>}
          <h3 className="mt-4 font-semibold">Regulatory source</h3>
          <Citation s={detail.source} />
          <h3 className="mt-4 font-semibold">Organisational evidence</h3>
          {detail.evidence.length ? detail.evidence.map((s, i) => <Citation key={i} s={s} />) : <p>No evidence was cited.</p>}
          <h3 className="mt-4 font-semibold">Risk history (newest first)</h3>
          {!detail.risk_history.length && <p>No risk assessment recorded.</p>}
          <ul>{[...detail.risk_history].reverse().map((r) => <RiskCard key={r.id} risk={r} />)}</ul>
          <form key={detail.id} onSubmit={addRisk} className="mt-4 grid grid-cols-2 gap-2">
            <h3 className="col-span-2 font-semibold">Add your assessment (1 to 5)</h3>
            {FACTORS.map((k) => <label key={k} className="capitalize">{k.replace("_", " ")}<input name={k} type="number" min={1} max={5} required className={field + " w-full"} /></label>)}
            <textarea name="rationale" required minLength={5} placeholder="Why these ratings?" aria-label="Rationale" className={field + " col-span-2"} />
            <button className="col-span-2 rounded bg-forest px-4 py-2 font-semibold text-white">Save assessment</button>
          </form>
        </div>
      )}
    </section>
  );
}
