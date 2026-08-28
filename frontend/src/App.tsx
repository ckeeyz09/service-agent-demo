import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { Console } from "./components/Console";
import { DecisionRail } from "./components/DecisionRail";
import { Scope } from "./components/Scope";
import { Signals } from "./components/Signals";
import type { Kpis, Persona, ScopePayload, Turn } from "./types";

type Tab = "console" | "signals" | "scope";

const pct = (v?: number | null) =>
  v === null || v === undefined ? "—" : `${Math.round(v * 100)}%`;

export default function App() {
  const [tab, setTab] = useState<Tab>("console");
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [scope, setScope] = useState<ScopePayload | null>(null);
  const [kpis, setKpis] = useState<Kpis | null>(null);
  const [activePersona, setActivePersona] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [moved, setMoved] = useState(0);
  const prevContainment = useRef<number | undefined>(undefined);

  useEffect(() => {
    api.personas().then((r) => setPersonas(r.personas)).catch(() => setError("api"));
    api.scope().then(setScope).catch(() => setError("api"));
    api.kpis().then(setKpis).catch(() => setError("api"));
  }, []);

  const choosePersona = async (id: string) => {
    setActivePersona(id);
    setTurns([]);
    setSelected(null);
    const s = await api.startSession(id);
    setSessionId(s.session_id);
  };

  const send = async (text: string) => {
    if (!sessionId) return;
    setBusy(true);
    try {
      const { turn, kpis: next } = await api.send(sessionId, text);
      setTurns((t) => [...t, turn]);
      setSelected(turn.turn_id);
      if (next.turn_containment_rate !== prevContainment.current) setMoved((m) => m + 1);
      prevContainment.current = next.turn_containment_rate;
      setKpis(next);
    } catch {
      setError("The agent service did not respond. Is the backend running on :8000?");
    } finally {
      setBusy(false);
    }
  };

  const resetAll = async () => {
    await api.reset();
    setTurns([]);
    setSelected(null);
    setSessionId(null);
    setActivePersona(null);
    setKpis(await api.kpis());
  };

  const current = turns.find((t) => t.turn_id === selected) ?? null;

  return (
    <div className="shell">
      <header className="masthead">
        <div className="wordmark">
          <strong>Cascade Fiber</strong>
          <span>Servicing agent · engagement prototype</span>
        </div>
        <div className="tabs">
          {(["console", "signals", "scope"] as Tab[]).map((t) => (
            <button key={t} aria-selected={tab === t} onClick={() => setTab(t)}>
              {t}
            </button>
          ))}
        </div>
        <button className="ghost" onClick={resetAll}>
          Reset demo
        </button>
      </header>

      <div className="ribbon">
        <div className={`ribbon-cell${moved ? " moved" : ""}`} key={`c-${moved}`}>
          <div className="k">Contained</div>
          <div className="v">{pct(kpis?.turn_containment_rate)}</div>
        </div>
        <div className="ribbon-cell">
          <div className="k">Grounded</div>
          <div className="v">{pct(kpis?.grounded_answer_rate)}</div>
        </div>
        <div className="ribbon-cell">
          <div className="k">Routed</div>
          <div className="v">{pct(kpis?.escalation_rate)}</div>
        </div>
        <div className="ribbon-cell">
          <div className="k">Gates held</div>
          <div className="v">{kpis?.policy_gate_blocks ?? 0}</div>
        </div>
        <div className="ribbon-cell">
          <div className="k">Credit issued</div>
          <div className="v">${(kpis?.credit_issued_total ?? 0).toFixed(2)}</div>
        </div>
        <div className="ribbon-cell">
          <div className="k">Contacts</div>
          <div className="v">{kpis?.sessions ?? 0}</div>
        </div>
      </div>

      {error && (
        <div className="callout warn" style={{ margin: "12px 16px" }}>
          {error === "api"
            ? "Cannot reach the agent service. Start it with: uvicorn app.main:app --reload --port 8000"
            : error}
        </div>
      )}

      {tab === "console" ? (
        <div className="board">
          <Console
            personas={personas}
            activePersona={activePersona}
            onPersona={choosePersona}
            turns={turns}
            selectedTurn={selected}
            onSelectTurn={setSelected}
            onSend={send}
            busy={busy}
          />
          <div className="column">
            <DecisionRail turn={current} />
          </div>
        </div>
      ) : tab === "signals" ? (
        <div className="column">
          <Signals
            kpis={kpis}
            scope={scope}
            onAssumptions={(v) => api.setAssumptions(v).then(setKpis)}
          />
        </div>
      ) : (
        <div className="column">
          <Scope scope={scope} />
        </div>
      )}
    </div>
  );
}
