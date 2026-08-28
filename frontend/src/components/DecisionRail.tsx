import { useState } from "react";
import type { RetrievalHit, TraceStep, Turn } from "../types";

/* The signature element.
   Everything the agent did to produce one reply, in order, expandable down to
   the SQL text and the retrieved policy sections. The argument this panel is
   making: an enterprise will not deploy an agent it cannot audit, and the
   fastest way to earn that trust in a room is to show the evidence chain next
   to the answer rather than promise that one exists. */

const KIND_LABEL: Record<TraceStep["kind"], string> = {
  resolve: "resolve",
  query: "warehouse",
  retrieve: "knowledge",
  gate: "gate",
  action: "action",
  handoff: "handoff",
};

function StepDetail({ step }: { step: TraceStep }) {
  const d = step.detail as Record<string, any>;

  if (step.kind === "query" && d.sql) {
    return (
      <div className="step-body">
        <pre className="sql">{String(d.sql)}</pre>
        <dl className="kv">
          <dt>params</dt>
          <dd className="mono">{JSON.stringify(d.params)}</dd>
          <dt>rows</dt>
          <dd>{String(d.row_count)}</dd>
        </dl>
      </div>
    );
  }

  if (step.kind === "retrieve") {
    const hits = (d.hits ?? []) as RetrievalHit[];
    return (
      <div className="step-body">
        <dl className="kv">
          <dt>corpus</dt>
          <dd>{String(d.corpus_size)} sections indexed</dd>
        </dl>
        {hits.map((h) => (
          <div key={h.chunk_id} className={`hit${h.citable ? "" : " excluded"}`}>
            <div className="hit-head">
              <span className="hit-doc">{h.doc_id}</span>
              <span className="tag know">{h.authority_label}</span>
              <span className="hit-score">{h.score.toFixed(2)}</span>
            </div>
            <div className="hit-heading">{h.heading}</div>
            <p className="hit-excerpt">{h.excerpt}</p>
            {h.excluded_reason ? (
              <span className="hit-flag">excluded — {h.excluded_reason}</span>
            ) : (
              <span className="hit-flag" style={{ color: "var(--ink-3)" }}>
                in force since {h.effective_date}
              </span>
            )}
          </div>
        ))}
      </div>
    );
  }

  if (step.kind === "gate") {
    return (
      <div className="step-body">
        <dl className="kv">
          <dt>rule</dt>
          <dd className="mono">{String(d.rule)}</dd>
          <dt>finding</dt>
          <dd>{String(d.detail)}</dd>
        </dl>
      </div>
    );
  }

  return (
    <div className="step-body">
      <dl className="kv">
        {Object.entries(d).map(([k, v]) => (
          <div key={k} style={{ display: "contents" }}>
            <dt>{k.replace(/_/g, " ")}</dt>
            <dd>{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Step({ step, index }: { step: TraceStep; index: number }) {
  const [open, setOpen] = useState(false);
  const verdict = step.kind === "gate" ? (step.detail as any).verdict : undefined;
  const classes = ["step", `k-${step.kind}`, verdict ? `v-${verdict}` : ""]
    .filter(Boolean)
    .join(" ");
  return (
    <li className={classes}>
      <button
        className="step-head"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        <span className="step-kind">
          {String(index + 1).padStart(2, "0")} {KIND_LABEL[step.kind]}
        </span>
        <span className="step-label">{step.label}</span>
        {step.ms > 0 && <span className="step-ms">{step.ms}ms</span>}
      </button>
      {open && <StepDetail step={step} />}
    </li>
  );
}

export function DecisionRail({ turn }: { turn: Turn | null }) {
  if (!turn) {
    return (
      <div className="rail">
        <div className="eyebrow">Decision rail</div>
        <p className="empty-rail">
          Send a message, then select any agent reply to open the evidence chain
          behind it — the queries it ran, the policy sections it retrieved and
          rejected, the gates it cleared, and any action it took or held.
        </p>
      </div>
    );
  }

  const held = turn.gates.filter((g) => g.verdict !== "pass").length;

  return (
    <div className="rail">
      <div className="eyebrow">
        Decision rail · {turn.turn_id} · {turn.latency_ms}ms
      </div>

      <div className="stack" style={{ marginBottom: 14 }}>
        <div className="bubble-meta" style={{ marginTop: 0, borderTop: "none", paddingTop: 0 }}>
          <span className="tag neutral">{turn.intent.replace(/_/g, " ")}</span>
          <span
            className={`tag ${
              turn.disposition === "contained"
                ? "pass"
                : turn.disposition === "approval_required"
                  ? "hold"
                  : "block"
            }`}
          >
            {turn.disposition.replace(/_/g, " ")}
          </span>
          <span className="tag neutral">verification {turn.verification}</span>
          <span className="tag neutral">composer {turn.composer}</span>
        </div>
        {held > 0 && (
          <div className="callout warn" style={{ fontSize: 12 }}>
            {held} gate{held > 1 ? "s" : ""} did not pass on this turn. That is the
            control plane doing its job, not an error.
          </div>
        )}
      </div>

      <ol className="rail-steps">
        {turn.trace.map((step, i) => (
          <Step key={`${turn.turn_id}-${i}`} step={step} index={i} />
        ))}
      </ol>

      {turn.handoff && (
        <>
          <div className="eyebrow" style={{ marginTop: 18 }}>
            Handoff packet
          </div>
          <div className="step-body">
            <dl className="kv">
              {Object.entries(turn.handoff).map(([k, v]) => (
                <div key={k} style={{ display: "contents" }}>
                  <dt>{k.replace(/_/g, " ")}</dt>
                  <dd>{Array.isArray(v) ? v.join(", ") || "—" : String(v ?? "—")}</dd>
                </div>
              ))}
            </dl>
          </div>
        </>
      )}
    </div>
  );
}
