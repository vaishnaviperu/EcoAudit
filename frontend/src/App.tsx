import Documents from "./Documents";
import Ask from "./Ask";
import Audits from "./Audits";
import Compliance from "./Compliance";
import Workflow from "./Workflow";
import { useCallback, useEffect, useState } from "react";

type Ready = { checks: Record<string, string> };
type Info = { version: string; gemini_model: string; gemini_configured: boolean };

const upcoming = [["Corrective actions", 4], ["Reports", 4], ["Settings", 4]] as const;

export default function App() {
  const [info, setInfo] = useState<Info>();
  const [ready, setReady] = useState<Ready>();
  const [error, setError] = useState("");
  const [gemini, setGemini] = useState("");
  const [busy, setBusy] = useState(false);

  const [page, setPage] = useState(location.hash);
  useEffect(() => {
    const change = () => setPage(location.hash);
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  const onCompliance = page === "#compliance";
  const onWorkflow = page === "#workflow";
  const onDashboard = !onCompliance && !onWorkflow;
  const link = (active: boolean) => "block rounded px-3 py-2 " + (active ? "bg-forest" : "hover:bg-white/10");

  const load = useCallback(async () => {
    setError("");
    try {
      const [i, r] = await Promise.all([fetch("/api/v1/system/info"), fetch("/api/v1/health/ready")]);
      if (!i.ok || (!r.ok && r.status !== 503)) throw new Error();
      setInfo(await i.json());
      setReady(await r.json());
    } catch {
      setInfo(undefined);
      setReady(undefined);
      setError("Can't reach the backend. Start it on port 8000, then refresh.");
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function testGemini() {
    setBusy(true);
    try {
      const r = await fetch("/api/v1/system/gemini-check", { method: "POST" });
      const body = await r.json();
      setGemini(r.ok ? "Gemini replied: " + body.reply : body.detail);
    } catch {
      setGemini("Can't reach the backend.");
    }
    setBusy(false);
  }

  const rows = [
    ["PostgreSQL", ready?.checks.database ?? "unknown"],
    ["Qdrant", ready?.checks.qdrant ?? "unknown"],
    ["Gemini API key", info ? (info.gemini_configured ? "set" : "missing") : "unknown"],
  ];
  const button = "rounded border px-4 py-2 font-semibold disabled:opacity-50";

  return (
    <div className="min-h-screen bg-paper font-sans text-navy md:flex">
      <aside className="bg-navy p-5 text-white md:w-60">
        <p className="text-xl font-semibold">EcoAudit AI</p>
        <nav className="mt-6 space-y-1">
          <a href="#dashboard" className={link(onDashboard)}>Dashboard</a>
          <a href="#compliance" className={link(onCompliance)}>Compliance</a>
          <a href="#workflow" className={link(onWorkflow)}>Workflow</a>
          {upcoming.map(([name, phase]) => (
            <p key={name} className="flex justify-between px-3 py-2 text-slate-400">
              {name}<span className="text-xs">Phase {phase}</span>
            </p>
          ))}
        </nav>
      </aside>
      <main className="flex-1 p-6 md:p-10">
        {onCompliance && <Compliance />}
        {onWorkflow && <Workflow />}
        <div hidden={!onDashboard}>
        <h1 className="text-3xl font-semibold">System status</h1>
        <p className="mt-1 text-slate-600">Service health and your document library.</p>
        {error && <p role="alert" className="mt-4 text-red-700">{error}</p>}
        <table className="mt-6 w-full max-w-xl border-t border-line">
          <tbody>
            {rows.map(([name, state]) => (
              <tr key={name} className="border-b border-line">
                <td className="py-3">{name}</td>
                <td className={"text-right font-semibold " + (state === "up" || state === "set" ? "text-forest" : "text-amber-700")}>{state}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="mt-6 flex gap-3">
          <button onClick={load} className={button + " border-line"}>Refresh status</button>
          <button onClick={testGemini} disabled={busy} className={button + " border-forest bg-forest text-white"}>
            {busy ? "Testing Gemini" : "Test Gemini"}
          </button>
        </div>
        <p role="status" className="mt-3">{gemini}</p>
        {info && <p className="mt-6 text-sm text-slate-500">Version {info.version}, model {info.gemini_model}</p>}
        <Audits />
        <Ask />
        <Documents />
        </div>
      </main>
    </div>
  );
}
