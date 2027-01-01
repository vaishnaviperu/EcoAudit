import { apiFetch } from "./api";
import { FormEvent, useEffect, useState } from "react";

type Row = { id: number; kind?: string; finding_id?: number; status: string; allowed: string[]; description?: string; requirement?: string; classification?: string; origin?: string; role?: string; due_date?: string | null; priority?: string; overdue?: boolean; audit_id?: string };
type Data = { findings: Row[]; items: Row[]; docs: { id: string; filename: string; status: string }[]; audits: { id: string; objective: string }[]; history: { id: number; kind: string; target_id: string; username: string; role: string; decision: string; comment: string; previous: string; new: string; created_at: string }[] };

type Reassessment = {
  id: number;
  finding_id: number;
  document_id: string;
  assessment_status: string;
  review_status: string;
  explanation: string;
  missing: string[];
  citations: {
    document_id: string;
    document_name?: string;
    page?: number | null;
    section?: string | null;
    text: string;
  }[];
  finding_status?: string;
  decided_by?: string;
};

const field = "rounded border border-line bg-white px-2 py-1";
const button = "rounded bg-forest px-3 py-1 font-semibold text-white";
const words = (s: string) => s.replace(/_/g, " ");

async function api(url: string, method = "GET", body?: object) {
  const token = sessionStorage.getItem("token");
  const r = await apiFetch("/api/v1" + url, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body && JSON.stringify(body),
  });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    if (r.status === 401) sessionStorage.removeItem("token");
    throw new Error(typeof e.detail === "string" ? e.detail : "Check the fields and try again.");
  }
  return r;
}
const values = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); return Object.fromEntries(new FormData(e.currentTarget)); };

export default function Workflow() {
  const [signedIn, setSignedIn] = useState(!!sessionStorage.getItem("token"));
  const [data, setData] = useState<Data>();
  const [message, setMessage] = useState("");
  const [reassessments, setReassessments] = useState<Record<number, Reassessment>>({});

  async function load() {
    const [q, docs, audits, history] = await Promise.all(["/workflow/queue", "/documents", "/audits", "/workflow/history"].map((u) => api(u).then((r) => r.json())));

    const saved = await Promise.all(
      q.findings.map(async (finding: Row) => {
        const response = await api(`/workflow/findings/${finding.id}/reassessments`);
        const rows = await response.json() as Reassessment[];
        return [finding.id, rows[0]] as const;
      })
    );

    setReassessments(
      Object.fromEntries(saved.filter((entry) => entry[1] !== undefined))
    );
    setData({ ...q, docs, audits, history });
  }
  const run = (task: () => Promise<unknown>) => {
    setMessage("");
    task().then(load).catch((e) => { setMessage(e.message); setSignedIn(!!sessionStorage.getItem("token")); });
  };
  useEffect(() => { if (signedIn) run(async () => {}); }, [signedIn]);

  if (!signedIn) return (
    <form className="max-w-sm space-y-2" onSubmit={(e) => {
      const body = values(e);
      api("/auth/login", "POST", body).then((r) => r.json()).then((u) => { sessionStorage.setItem("token", u.token); setMessage(""); setSignedIn(true); }).catch((x) => setMessage(x.message));
    }}>
      <h1 className="text-3xl font-semibold">Sign in</h1>
      <input name="username" required placeholder="Username" aria-label="Username" className={field + " w-full"} />
      <input name="password" type="password" required placeholder="Password" aria-label="Password" className={field + " w-full"} />
      <button className={button}>Sign in</button>
      <p role="alert" className="text-red-700">{message}</p>
    </form>
  );

  function act(kind: string, row: Row, decision: string) {
    let document_id = "";
    if (decision === "submit_evidence") {
      document_id = (document.getElementById("evidence") as HTMLSelectElement).value;
      if (!document_id) return setMessage("Choose an evidence document first.");
    }
    const comment = window.prompt(`Confirm "${words(decision)}" for ${kind} ${row.id}. Comment:`, "");
    if (comment !== null) run(() => api(`/workflow/${kind}/${row.id}/decision`, "POST", { decision, comment, document_id }));
  }
  const buttons = (kind: string, row: Row) => row.allowed.map((d) => <button key={d} className={button + " mr-2 mt-1"} onClick={() => act(kind, row, d)}>{words(d)}</button>);

  async function startReassessment(findingId: number) {
    const select = document.getElementById(`reassessment-evidence-${findingId}`) as HTMLSelectElement | null;
    const document_id = select?.value;
    if (!document_id) {
      setMessage("Choose the document submitted for this accepted evidence request.");
      return;
    }

    setMessage("");
    try {
      const response = await api(`/workflow/findings/${findingId}/reassess`, "POST", { document_id });
      const result = await response.json();
      setReassessments((current) => ({ ...current, [findingId]: result }));
      setMessage(`AI reassessment created for finding ${findingId}. Reviewer decision required.`);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not reassess finding.");
    }
  }

  async function reviewReassessment(findingId: number, decision: "accept" | "reject") {
    const assessment = reassessments[findingId];
    if (!assessment) return;

    const comment = window.prompt(
      `Add a reviewer comment for ${decision} (required for audit context):`,
      ""
    );
    if (comment === null) return;

    setMessage("");
    try {
      const response = await api(
        `/workflow/reassessments/${assessment.id}/review`,
        "POST",
        { decision, comment }
      );
      const result = await response.json();
      setReassessments((current) => ({
        ...current,
        [findingId]: { ...assessment, ...result },
      }));
      await load();
      setMessage(`Reassessment ${decision}ed. Finding ${findingId} is now ${words(result.finding_status)}.`);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not save reviewer decision.");
    }
  }
  const input = (name: string, label: string, type = "text", value = "") => <input name={name} type={type} required defaultValue={value} placeholder={label} aria-label={label} className={field} />;
  const priority = <select name="priority" aria-label="Priority" className={field}>{["medium", "critical", "high", "low"].map((p) => <option key={p}>{p}</option>)}</select>;

  return (
    <section className="max-w-4xl">
      <h1 className="text-3xl font-semibold">Workflow</h1>
      <p role="alert" className="text-red-700">{message}</p>
      {!data && !message && <p>Loading</p>}
      {data && <>
        <label className="mt-4 block">Evidence to submit (upload it on the Dashboard first)
          <select id="evidence" className={field + " ml-2"}><option value="">Choose document</option>{data.docs.filter((d) => d.status === "completed").map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}</select>
        </label>
        <h2 className="mt-6 text-xl font-semibold">Actions and evidence requests</h2>
        {!data.items.length && <p>Nothing yet.</p>}
        {data.items.map((i) => (
          <div key={i.id} className="border-b border-line py-2">
            <p><b>{words(i.status)}</b>{i.overdue && <b className="text-red-700"> overdue</b>} · {i.kind} {i.id}, finding {i.finding_id}{i.origin === "ai" && " · AI suggestion"}</p>
            <p>{i.description} ({i.priority}, {i.role}, due {i.due_date ?? "not set"})</p>
            {buttons(i.kind!, i)}
            {i.kind === "action" && i.status === "draft" && i.allowed.length > 0 && (
              <details><summary>Edit draft</summary>
                <form className="flex flex-wrap gap-2" onSubmit={(e) => { const body = values(e); run(() => api(`/workflow/items/${i.id}`, "PATCH", body)); }}>
                  {input("description", "Description", "text", i.description)}{priority}{input("role", "Responsible role", "text", i.role)}{input("due_date", "Due date", "date", i.due_date ?? "")}{input("outcome", "Expected outcome")}{input("required_evidence", "Required evidence")}
                  <button className={button}>Save draft</button>
                </form>
              </details>
            )}
          </div>
        ))}
        <h2 className="mt-6 text-xl font-semibold">Finding review</h2>
        {!data.findings.length && <p>Run an audit to create findings.</p>}
        {data.findings.map((f) => (
          <div key={f.id} className="border-b border-line py-2">
            <p><b>{words(f.status)}</b> · finding {f.id}, {words(f.classification!)}</p>
            <p>{f.requirement}</p>
            {buttons("finding", f)}
            <button className="underline" onClick={() => run(() => api(`/workflow/findings/${f.id}/generate`, "POST"))}>Draft the AI action</button>

            <div className="mt-3 rounded border border-line p-3">
              <h3 className="font-semibold">Evidence reassessment</h3>
              <p className="mt-1 text-sm text-slate-600">
                Select the document linked to an accepted evidence request for this finding.
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                <select
                  id={`reassessment-evidence-${f.id}`}
                  aria-label={`Evidence document for finding ${f.id}`}
                  className={field}
                  defaultValue=""
                >
                  <option value="">Choose submitted evidence</option>
                  {data.docs.filter((d) => d.status === "completed").map((d) => (
                    <option key={d.id} value={d.id}>{d.filename}</option>
                  ))}
                </select>
                <button className={button} onClick={() => startReassessment(f.id)}>
                  Run AI reassessment
                </button>
              </div>

              {reassessments[f.id] && (
                <div className="mt-3 border-t border-line pt-3">
                  <p>
                    <b>AI assessment:</b> {words(reassessments[f.id].assessment_status)}
                    {" · "}
                    <b>Review:</b> {words(reassessments[f.id].review_status)}
                  </p>
                  <p className="mt-2">{reassessments[f.id].explanation}</p>

                  {reassessments[f.id].missing?.length > 0 && (
                    <div className="mt-2">
                      <b>Still missing</b>
                      <ul className="list-disc pl-5">
                        {reassessments[f.id].missing.map((item, index) => (
                          <li key={index}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <h4 className="mt-3 font-semibold">Evidence citations</h4>
                  {!reassessments[f.id].citations?.length && <p>No valid citations returned.</p>}
                  {reassessments[f.id].citations?.map((citation, index) => (
                    <div key={index} className="mt-2 rounded bg-slate-50 p-2 text-sm">
                      <b>{citation.document_name || citation.document_id}</b>
                      {citation.page != null && ` · Page ${citation.page}`}
                      {citation.section && ` · ${citation.section}`}
                      <p className="mt-1">{citation.text}</p>
                    </div>
                  ))}

                  {reassessments[f.id].review_status === "pending" && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button className={button} onClick={() => reviewReassessment(f.id, "accept")}>
                        Accept assessment
                      </button>
                      <button
                        className="rounded border border-line px-3 py-1 font-semibold"
                        onClick={() => reviewReassessment(f.id, "reject")}
                      >
                        Reject assessment
                      </button>
                    </div>
                  )}
                  {reassessments[f.id].review_status !== "pending" && (
                    <p className="mt-3 text-sm font-semibold">
                      Reviewer decision recorded: {words(reassessments[f.id].review_status)}.
                    </p>
                  )}
                </div>
              )}
            </div>
            <details><summary>New action or evidence request</summary>
              <form className="flex flex-wrap gap-2" onSubmit={(e) => { const body = values(e); run(() => api("/workflow/items", "POST", { ...body, finding_id: f.id })); }}>
                <select name="kind" aria-label="Type" className={field}><option value="action">Action</option><option value="request">Evidence request</option></select>
                {input("description", "Action or evidence needed")}{priority}{input("role", "Responsible role")}{input("due_date", "Due date", "date")}
                <input name="reason" placeholder="Reason" aria-label="Reason" className={field} />
                <button className={button}>Create</button>
              </form>
            </details>
          </div>
        ))}
        <h2 className="mt-6 text-xl font-semibold">Audit reports</h2>
        {data.audits.map((a) => <p key={a.id} className="py-1"><button className="underline" onClick={() => run(async () => {
          const url = URL.createObjectURL(await (await api(`/reports/${a.id}.pdf`)).blob());
          Object.assign(document.createElement("a"), { href: url, download: `audit-${a.id}.pdf` }).click();
          URL.revokeObjectURL(url);
        })}>Download PDF</button> {a.objective}</p>)}
        <h2 className="mt-6 text-xl font-semibold">Approval history</h2>
        {data.history.map((h) => <p key={h.id} className="border-b border-line py-1 text-sm">{h.created_at.slice(0, 16).replace("T", " ")} UTC · {h.username} ({h.role}) · {h.kind} {h.target_id.slice(0, 8)} · {words(h.decision)}: {words(h.previous || "new")} to {words(h.new)} {h.comment}</p>)}
      </>}
    </section>
  );
}
