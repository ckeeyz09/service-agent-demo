import { useEffect, useRef, useState } from "react";
import type { Persona, Turn } from "../types";

interface Props {
  personas: Persona[];
  activePersona: string | null;
  onPersona: (id: string) => void;
  turns: Turn[];
  selectedTurn: string | null;
  onSelectTurn: (id: string) => void;
  onSend: (text: string) => void;
  busy: boolean;
}

function dispositionClass(t: Turn) {
  return t.disposition === "contained"
    ? "contained"
    : t.disposition === "approval_required"
      ? "approval_required"
      : "escalated";
}

export function Console({
  personas,
  activePersona,
  onPersona,
  turns,
  selectedTurn,
  onSelectTurn,
  onSend,
  busy,
}: Props) {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  const persona = personas.find((p) => p.id === activePersona) ?? null;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns.length]);

  const submit = (text: string) => {
    const value = text.trim();
    if (!value || busy) return;
    onSend(value);
    setDraft("");
  };

  return (
    <>
      <div className="column">
        <div className="pad">
          <div className="eyebrow">Who is contacting us</div>
          {personas.map((p) => (
            <button
              key={p.id}
              className="persona"
              aria-pressed={p.id === activePersona}
              onClick={() => onPersona(p.id)}
            >
              <h4>
                {p.name}
                {!p.authorized && (
                  <span className="tag block" style={{ marginLeft: 8 }}>
                    unauthorized
                  </span>
                )}
              </h4>
              <p>{p.context}</p>
              <span className="proves">{p.proves}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="column center">
        <div className="transcript">
          {turns.length === 0 && (
            <div className="callout" style={{ maxWidth: "60ch" }}>
              {persona
                ? `Signed in as ${persona.name}. Pick a question below, or type your own — the agent will answer from her actual records and the policy in force today.`
                : "Choose a customer on the left to open a servicing session."}
            </div>
          )}

          {turns.map((t) => (
            <div key={t.turn_id} style={{ display: "contents" }}>
              <div className="bubble customer">{t.utterance}</div>
              <button
                className={`bubble agent ${dispositionClass(t)}`}
                aria-pressed={t.turn_id === selectedTurn}
                onClick={() => onSelectTurn(t.turn_id)}
              >
                {t.reply}
                <div className="bubble-meta">
                  <span
                    className={`tag ${
                      t.disposition === "contained"
                        ? "pass"
                        : t.disposition === "approval_required"
                          ? "hold"
                          : "block"
                    }`}
                  >
                    {t.disposition.replace(/_/g, " ")}
                  </span>
                  <span className="tag neutral">{t.intent.replace(/_/g, " ")}</span>
                  <span className="tag neutral">{t.latency_ms}ms</span>
                  <span className="tag neutral">
                    {t.trace.length} steps · {t.gates.length} gates
                  </span>
                  {t.composer_fallback && (
                    <span className="tag block">composer reverted</span>
                  )}
                </div>
                {t.citations.length > 0 && (
                  <div className="cites">
                    Grounded in{" "}
                    {t.citations.map((c, i) => (
                      <span key={c.doc_id + c.heading}>
                        {i > 0 && "; "}
                        <code>{c.doc_id}</code> {c.heading} (in force{" "}
                        {c.effective_date})
                      </span>
                    ))}
                  </div>
                )}
              </button>
            </div>
          ))}
          <div ref={endRef} />
        </div>

        <div className="composer-bar">
          {persona && (
            <div className="suggested">
              {persona.prompts.map((p) => (
                <button key={p} onClick={() => submit(p)} disabled={busy}>
                  {p}
                </button>
              ))}
            </div>
          )}
          <div className="entry">
            <input
              value={draft}
              placeholder={persona ? "Type a customer message" : "Choose a customer first"}
              disabled={!persona || busy}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submit(draft)}
            />
            <button onClick={() => submit(draft)} disabled={!persona || busy}>
              {busy ? "Working" : "Send"}
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
