import { apiFetch } from "./api";
import { FormEvent, useState } from "react";

type Result = {
  status: "answered" | "partial" | "insufficient_evidence";
  facts: { statement: string; sources: number[] }[];
  assumptions: string[];
  missing_evidence: string[];
  citations: { id: number; document_name: string; page: number | null; section: string; text: string }[];
};

export default function Ask() {
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function ask(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true); setError(""); setResult(undefined);
    try {
      const r = await apiFetch("/api/v1/rag/query", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const data = await r.json();
      if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check your question and try again.");
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    }
    setBusy(false);
  }
  const field = "rounded border border-line bg-white px-3 py-2";
  const list = (title: string, items: string[]) => items.length > 0 && (
    <><h3 className="mt-4 font-semibold">{title}</h3><ul className="list-disc pl-5">{items.map((x) => <li key={x}>{x}</li>)}</ul></>
  );

  return (
    <section className="mt-12 max-w-3xl">
      <h2 className="text-2xl font-semibold">Ask your documents</h2>
      <form onSubmit={ask} className="mt-4 flex flex-wrap gap-2">
        <input name="question" required minLength={3} maxLength={1000} placeholder="How often is effluent pH measured?" aria-label="Question" className={field + " w-full"} />
        <select name="category" aria-label="Category" className={field}>
          <option value="">All documents</option><option value="evidence">Evidence</option><option value="regulation">Regulations</option><option value="policy">Policies</option>
        </select>
        <input name="jurisdiction" placeholder="Jurisdiction (optional)" className={field} />
        <button disabled={busy} className="rounded bg-forest px-4 py-2 font-semibold text-white disabled:opacity-50">{busy ? "Searching" : "Ask"}</button>
      </form>
      {error && <p role="alert" className="mt-3 text-red-700">{error}</p>}
      {!result && !error && !busy && <p className="mt-3 text-slate-500">Answers cite your uploaded documents. Review them before acting.</p>}
      {result && (
        <div aria-live="polite" className="mt-4">
          {result.status === "insufficient_evidence" && <p className="border-l-4 border-amber-600 pl-3 font-semibold">Not enough evidence to answer. This does not show non-compliance.</p>}
          {result.status === "partial" && <p className="text-amber-700">Partial answer: check the missing evidence.</p>}
          {result.facts.map((f, i) => <p key={i} className="mt-2">{f.statement} {f.sources.map((n) => `[${n}]`).join("")}</p>)}
          {list("Assumptions", result.assumptions)}
          {list("Missing evidence", result.missing_evidence)}
          {result.citations.map((c) => (
            <details key={c.id} className="mt-2 border-b border-line pb-2">
              <summary className="cursor-pointer">[{c.id}] {c.document_name}{c.page ? `, page ${c.page}` : ""}{c.section ? `, ${c.section}` : ""}</summary>
              <p className="mt-2 whitespace-pre-wrap text-slate-600">{c.text}</p>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}
