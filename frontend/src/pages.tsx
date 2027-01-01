import { FormEvent, useCallback, useEffect, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, apiFetch, Count, Risk, User } from "./api";

const field = "rounded border border-slate-400 bg-white px-3 py-2";
const button = "rounded bg-forest px-4 py-2 font-semibold text-white";
const words = (s: string) => s.replace(/_/g, " ");

function useData<T>(url: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const load = useCallback(() => {
    setError("");
    api<T>(url).then(setData).catch((e) => setError(e.message));
  }, [url]);
  useEffect(load, [load]);
  const state = error ? <p role="alert" className="text-red-700">{error} <button className="underline" onClick={load}>Retry</button></p> : !data && <p role="status">Loading</p>;
  return { data, state, load };
}

function Chart({ title, data }: { title: string; data: Count[] }) {
  return (
    <div className="rounded border border-line bg-white p-4">
      <h2 className="font-semibold">{title}: {data.reduce((n, d) => n + d.count, 0)}</h2>
      {data.length ? (
        <ResponsiveContainer width="100%" height={Math.max(120, data.length * 40)}>
          <BarChart data={data.map((d) => ({ ...d, name: words(d.name) }))} layout="vertical">
            <XAxis type="number" allowDecimals={false} /><YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 12 }} />
            <Tooltip /><Bar dataKey="count" fill="#1f5c43" />
          </BarChart>
        </ResponsiveContainer>
      ) : <p className="text-slate-500">No records yet.</p>}
    </div>
  );
}

export function Dashboard() {
  const { data, state, load } = useData<Record<string, Count[]>>("/dashboard");
  return (
    <>
      <button className="underline" onClick={load}>Refresh</button>
      {state}
      {data && <div className="mt-3 grid gap-4 lg:grid-cols-2">{Object.entries(data).map(([k, v]) => <Chart key={k} title={k[0].toUpperCase() + k.slice(1)} data={v} />)}</div>}
    </>
  );
}

export function Risks() {
  const { data, state } = useData<Risk[]>("/risks");
  if (!data) return <>{state}</>;
  if (!data.length) return <p>No risk assessments yet. Run an audit first.</p>;
  const levels = [...new Set(data.map((r) => r.level))].map((name) => ({ name, count: data.filter((r) => r.level === name).length }));
  return (
    <>
      <Chart title="Findings by latest risk level" data={levels} />
      <p className="mt-3 text-sm text-slate-600">Add a new assessment from a finding on the Findings page.</p>
      {data.map((r) => (
        <div key={r.finding_id} className="border-b border-line py-3">
          <p className="font-semibold capitalize">{r.level}{r.score != null && `, ${r.score}`} · {r.domain} · finding {r.finding_id}</p>
          <p>{r.requirement}</p>
          <p className="text-sm">{Object.entries(r.factors).map(([k, v]) => `${words(k)}: ${v ?? "not rated"}`).join(" · ")}</p>
          <p className="text-sm text-slate-600">{r.rationale}</p>
        </div>
      ))}
    </>
  );
}

export function Reports() {
  const { data, state } = useData<{ id: string; objective: string }[]>("/audits");
  const [pdf, setPdf] = useState<{ url: string; id: string }>();
  const [message, setMessage] = useState("");
  useEffect(() => () => { if (pdf) URL.revokeObjectURL(pdf.url); }, [pdf]);
  async function view(id: string) {
    setMessage("Generating report"); setPdf(undefined);
    const r = await apiFetch(`/api/v1/reports/${id}.pdf`).catch(() => null);
    if (!r?.ok) return setMessage("Could not generate the report. A running audit has none yet.");
    setPdf({ id, url: URL.createObjectURL(await r.blob()) }); setMessage("");
  }
  return (
    <>
      {state}
      {data && !data.length && <p>No audits yet.</p>}
      {data?.map((a) => <p key={a.id} className="py-1"><button className="underline" onClick={() => view(a.id)}>View report</button> {a.objective}</p>)}
      <p role="status">{message}</p>
      {pdf && <><a className={button + " inline-block"} href={pdf.url} download={`audit-${pdf.id}.pdf`}>Download PDF</a><iframe title="Audit report" src={pdf.url} className="mt-3 h-[75vh] w-full border border-line" /></>}
    </>
  );
}

export function Settings({ user }: { user: User }) {
  const org = useData<{ name: string; jurisdiction: string }>("/organisation");
  const [message, setMessage] = useState("");
  const reviewer = user.role === "reviewer";
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    api("/organisation", "PUT", Object.fromEntries(new FormData(e.currentTarget))).then(() => setMessage("Saved")).catch((x) => setMessage(x.message));
  }
  return (
    <>
      {org.state}
      {org.data && (
        <form onSubmit={save} className="max-w-md space-y-3">
          <label className="block">Organisation name<input name="name" required minLength={2} disabled={!reviewer} defaultValue={org.data.name} className={field + " w-full"} /></label>
          <label className="block">Default jurisdiction<input name="jurisdiction" disabled={!reviewer} defaultValue={org.data.jurisdiction} className={field + " w-full"} /></label>
          {reviewer && <button className={button}>Save</button>}
          <p role="status">{message}</p>
        </form>
      )}
      {reviewer && <Users me={user.username} />}
      <SystemStatus canTest={user.role !== "viewer"} />
    </>
  );
}

function Users({ me }: { me: string }) {
  const { data, state, load } = useData<{ id: number; username: string; role: string }[]>("/users");
  return (
    <div className="mt-8 max-w-md">
      <h2 className="text-xl font-semibold">Users</h2>
      {state}
      {data?.map((u) => (
        <label key={u.id} className="flex justify-between border-b border-line py-2">{u.username}
          <select className={field} value={u.role} disabled={u.username === me}
            onChange={(e) => { const role = e.target.value; if (confirm(`Make ${u.username} a ${role}?`)) api(`/users/${u.id}`, "PATCH", { role }).then(load).catch((x) => alert(x.message)); }}>
            {["viewer", "contributor", "reviewer"].map((r) => <option key={r}>{r}</option>)}
          </select>
        </label>
      ))}
    </div>
  );
}

function SystemStatus({ canTest }: { canTest: boolean }) {
  const [rows, setRows] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const load = useCallback(async () => {
    try {
      const info = await api<{ version: string; gemini_model: string; gemini_configured: boolean }>("/system/info");
      const ready = await (await apiFetch("/api/v1/health/ready")).json(); // 503 still lists the checks
      setRows([`PostgreSQL: ${ready.checks.database}`, `Qdrant: ${ready.checks.qdrant}`,
        `Gemini key: ${info.gemini_configured ? "set" : "missing"}`, `Version ${info.version}, model ${info.gemini_model}`]);
    } catch {
      setMessage("Can't reach the backend.");
    }
  }, []);
  useEffect(() => { load(); }, [load]);
  return (
    <div className="mt-8 max-w-md">
      <h2 className="text-xl font-semibold">System status</h2>
      {rows.map((r) => <p key={r}>{r}</p>)}
      {canTest && <button className={button + " mt-2"} onClick={() => { setMessage("Testing Gemini"); api<{ reply: string }>("/system/gemini-check", "POST").then((r) => setMessage("Gemini replied: " + r.reply)).catch((e) => setMessage(e.message)); }}>Test Gemini</button>}
      <p role="status">{message}</p>
    </div>
  );
}
