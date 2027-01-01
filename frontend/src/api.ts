export type Count = { name: string; count: number };
export type User = { username: string; role: "viewer" | "contributor" | "reviewer" };
export type Risk = { finding_id: number; requirement: string; domain: string; level: string; score: number | null; factors: Record<string, number | null>; rationale: string };

/** The only place that calls fetch: adds the token and signs out when a session expires. */
export async function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const open = url.endsWith("/auth/login") || url.endsWith("/auth/register");
  const token = open ? null : sessionStorage.getItem("token");
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const r = await fetch(url, { ...init, headers });
  if (r.status === 401 && token) {
    sessionStorage.removeItem("token");
    location.reload();
  }
  return r;
}

export async function api<T>(url: string, method = "GET", body?: object): Promise<T> {
  const r = await apiFetch("/api/v1" + url, { method, headers: body ? { "Content-Type": "application/json" } : undefined, body: body && JSON.stringify(body) });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : `Request failed (${r.status})`);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}
