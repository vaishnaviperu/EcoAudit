import { apiFetch } from "./api";
import { FormEvent, useCallback, useEffect, useState } from "react";

type Doc = { id: string; filename: string; status: string; chunks: number; error: string };
type Hit = { document_name: string; page: number | null; section: string; text: string };

export default function Documents() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [hits, setHits] = useState<Hit[]>([]);
  const [message, setMessage] = useState("");

  async function call(url: string, init?: RequestInit) {
    const r = await apiFetch("/api/v1" + url, init);
    if (!r.ok) {
      const body = await r.json().catch(() => ({}));
      throw new Error(typeof body.detail === "string" ? body.detail : "Request failed");
    }
    return r.status === 204 ? null : r.json();
  }
  const run = (task: () => Promise<void>) => { setMessage(""); task().catch((e) => setMessage(e.message)); };
  const load = useCallback(() => call("/documents").then(setDocs).catch((e) => setMessage(e.message)), []);
  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [load]);

  function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => { await call("/documents/upload", { method: "POST", body: new FormData(form) }); form.reset(); await load(); });
  }
  function search(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const q = String(new FormData(e.currentTarget).get("q"));
    run(async () => {
      const found: Hit[] = await call("/rag/search?q=" + encodeURIComponent(q));
      setHits(found);
      if (!found.length) setMessage("No matching passages.");
    });
  }
  const field = "rounded border border-line bg-white px-3 py-2";
  const button = "rounded bg-forest px-4 py-2 font-semibold text-white";

  return (
    <section className="mt-12 max-w-3xl">
      <h2 className="text-2xl font-semibold">Knowledge base</h2>
      <form onSubmit={upload} className="mt-4 flex flex-wrap gap-2">
        <input type="file" name="file" required accept=".pdf,.docx,.csv,.md" className={field} aria-label="File" />
        <select name="category" className={field} aria-label="Category">
          <option value="evidence">Evidence</option><option value="regulation">Regulation</option><option value="policy">Policy</option>
        </select>
        <input name="jurisdiction" placeholder="Jurisdiction" className={field} />
        <input name="version" placeholder="Version" className={field} />
        <button className={button}>Upload</button>
      </form>
      <p role="alert" className="mt-2 text-amber-700">{message}</p>
      <ul className="divide-y divide-line">
        {docs.map((d) => (
          <li key={d.id} className="flex justify-between gap-4 py-2">
            <span>{d.filename} <span className="text-slate-500">{d.status}, {d.chunks} chunks {d.error}</span></span>
            <button className="text-red-700" onClick={() => run(async () => { await call("/documents/" + d.id, { method: "DELETE" }); setHits([]); await load(); })}>Delete</button>
          </li>
        ))}
      </ul>
      {!docs.length && <p className="text-slate-500">No documents yet. Upload one to begin.</p>}
      <form onSubmit={search} className="mt-6 flex gap-2">
        <input name="q" required minLength={2} placeholder="Search your documents" className={field + " flex-1"} />
        <button className={button}>Search</button>
      </form>
      {hits.map((h, i) => (
        <blockquote key={i} className="mt-3 border-l-4 border-forest pl-3">
          <p>{h.text}</p>
          <cite className="text-sm text-slate-500">{h.document_name}{h.page ? `, page ${h.page}` : ""}{h.section ? `, ${h.section}` : ""}</cite>
        </blockquote>
      ))}
    </section>
  );
}
