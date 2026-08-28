import type { Kpis, Persona, ScopePayload, Turn } from "./types";

// One id per browser tab. The hosted demo may be open by several people at
// once, and each of them needs their own warehouse, sessions and metrics —
// otherwise one person's "Reset demo" clears somebody else's screen.
const CLIENT_ID = crypto.randomUUID();

async function call<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", "X-Client-Id": CLIENT_ID },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${path} returned ${res.status}`);
  return (await res.json()) as T;
}

export const api = {
  personas: () => call<{ personas: Persona[] }>("/personas"),
  scope: () => call<ScopePayload>("/scope"),
  startSession: (persona_id: string) =>
    call<{ session_id: string; verification: string }>("/session", { persona_id }),
  send: (session_id: string, text: string) =>
    call<{ turn: Turn; kpis: Kpis }>("/message", { session_id, text }),
  kpis: () => call<Kpis>("/kpis"),
  setAssumptions: (values: Record<string, number>) =>
    call<Kpis>("/assumptions", { values }),
  reset: () => call<{ ok: boolean }>("/reset", {}),
};
