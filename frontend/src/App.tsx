import { FormEvent, useEffect, useState } from "react";
import { BookOpen, ClipboardCheck, FileText, Gauge, ListChecks, LogOut, Search, Settings as Cog, ShieldAlert } from "lucide-react";
import { api, User } from "./api";
import Ask from "./Ask";
import Audits from "./Audits";
import Compliance from "./Compliance";
import Documents from "./Documents";
import Workflow from "./Workflow";
import { Dashboard, Reports, Risks, Settings } from "./pages";

const PAGES = [
  ["dashboard", "Dashboard", Gauge], ["knowledge", "Knowledge base", BookOpen], ["audits", "Audits", Search],
  ["compliance", "Findings", ClipboardCheck], ["risks", "Risks", ShieldAlert], ["workflow", "Actions and approvals", ListChecks],
  ["reports", "Reports", FileText], ["settings", "Organisation", Cog],
] as const;

function SignIn({ done }: { done: (u: User) => void }) {
  const [register, setRegister] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true); setMessage("");
    try {
      if (register) await api("/auth/register", "POST", body);
      const u = await api<User & { token: string }>("/auth/login", "POST", body);
      sessionStorage.setItem("token", u.token);
      done(u);
    } catch (x) {
      setMessage((x as Error).message);
    }
    setBusy(false);
  }
  const field = "w-full rounded border border-slate-400 px-3 py-2";
  return (
    <main className="grid min-h-screen place-items-center bg-navy p-4 font-sans text-navy">
      <form onSubmit={submit} className="w-full max-w-sm space-y-3 rounded bg-paper p-6">
        <h1 className="text-2xl font-semibold">EcoAudit AI</h1>
        <label className="block">Username<input name="username" required minLength={3} autoComplete="username" className={field} /></label>
        <label className="block">Password<input name="password" type="password" required minLength={register ? 10 : 1} autoComplete={register ? "new-password" : "current-password"} className={field} /></label>
        <button disabled={busy} className="w-full rounded bg-forest py-2 font-semibold text-white disabled:opacity-50">{register ? "Create account" : "Sign in"}</button>
        <p role="alert" className="text-red-700">{message}</p>
        <button type="button" className="underline" onClick={() => setRegister(!register)}>{register ? "I have an account" : "Register (read-only access)"}</button>
      </form>
    </main>
  );
}

export default function App() {
  const [user, setUser] = useState<User>();
  const [checking, setChecking] = useState(!!sessionStorage.getItem("token"));
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const change = () => setHash(location.hash);
    addEventListener("hashchange", change);
    if (checking) api<User>("/auth/me").then(setUser).catch(() => {}).finally(() => setChecking(false));
    return () => removeEventListener("hashchange", change);
  }, []);
  if (checking) return <p role="status" className="p-6">Loading</p>;
  if (!user) return <SignIn done={setUser} />;
  const page = PAGES.find(([id]) => "#" + id === hash) ?? PAGES[0];

  async function signOut() {
    await api("/auth/logout", "POST").catch(() => {});
    sessionStorage.removeItem("token");
    setUser(undefined);
  }
  return (
    <div className="min-h-screen bg-paper font-sans text-navy md:flex">
      <aside className="bg-navy p-4 text-white md:w-60 md:shrink-0">
        <p className="text-xl font-semibold">EcoAudit AI</p>
        <nav className="mt-4 flex flex-wrap gap-1 md:flex-col">
          {PAGES.map(([id, name, Icon]) => (
            <a key={id} href={"#" + id} aria-current={id === page[0] ? "page" : undefined} className={"flex items-center gap-2 rounded px-3 py-2 " + (id === page[0] ? "bg-forest" : "hover:bg-white/10")}>
              <Icon size={18} aria-hidden />{name}
            </a>
          ))}
          <button onClick={signOut} className="flex items-center gap-2 px-3 py-2 text-slate-300"><LogOut size={18} aria-hidden />Sign out {user.username} ({user.role})</button>
        </nav>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-8">
        {page[0] !== "compliance" && page[0] !== "workflow" && <h1 className="mb-4 text-3xl font-semibold">{page[1]}</h1>}
        {page[0] === "dashboard" && <Dashboard />}
        {page[0] === "knowledge" && <><Documents /><Ask /></>}
        {page[0] === "audits" && <Audits />}
        {page[0] === "compliance" && <Compliance />}
        {page[0] === "risks" && <Risks />}
        {page[0] === "workflow" && <Workflow />}
        {page[0] === "reports" && <Reports />}
        {page[0] === "settings" && <Settings user={user} />}
      </main>
    </div>
  );
}
