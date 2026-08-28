import { useState } from "react";
import type { Kpis, ScopePayload } from "../types";

const pct = (v?: number | null) => (v === null || v === undefined ? "—" : `${Math.round(v * 100)}%`);
const money = (v: number) => {
  const sign = v < 0 ? "-" : "";
  const a = Math.abs(v);
  if (a >= 1_000_000) return `${sign}$${(a / 1_000_000).toFixed(1)}M`;
  if (a >= 1000) return `${sign}$${(a / 1000).toFixed(0)}k`;
  return `${sign}$${a.toFixed(0)}`;
};

const ASSUMPTION_LABELS: Record<string, string> = {
  monthly_contacts: "Contacts per month",
  in_scope_share: "Share in MVP scope",
  human_cost_per_contact: "Human cost / contact",
  agent_cost_per_contact: "Agent cost / contact",
  handoff_aht_saving_minutes: "AHT saved on handoff (min)",
  human_cost_per_minute: "Human cost / minute",
};

interface Props {
  kpis: Kpis | null;
  scope: ScopePayload | null;
  onAssumptions: (values: Record<string, number>) => void;
}

export function Signals({ kpis, scope, onAssumptions }: Props) {
  const [edits, setEdits] = useState<Record<string, string>>({});
  if (!kpis) return <div className="sheet">Loading.</div>;

  const v = kpis.value;
  const tree = scope?.kpi_tree;

  const apply = () => {
    const parsed: Record<string, number> = {};
    for (const [k, raw] of Object.entries(edits)) {
      const n = Number(raw);
      if (!Number.isNaN(n)) parsed[k] = n;
    }
    if (Object.keys(parsed).length) onAssumptions(parsed);
  };

  return (
    <div className="sheet">
      <h2>Signals</h2>
      <p className="lede">
        Measured from this session, not modelled. Every number here is computed from
        the same turn records the agent emits while answering, which is the point:
        if a metric cannot be produced by the code path that produces the answer,
        the agent is not designed to move it and it does not belong on a commitment
        list.
      </p>

      <section>
        <h3>Observed this session · {kpis.turns} turns across {kpis.sessions} contacts</h3>
        <div className="cards">
          <div className="card">
            <div className="k">Contained</div>
            <div className="v">{pct(kpis.turn_containment_rate)}</div>
            <div className="n">
              Answers resolved with no human involved. {pct(kpis.containment_rate)} of
              whole contacts ended contained.
            </div>
          </div>
          <div className="card">
            <div className="k">Routed to a person</div>
            <div className="v">{pct(kpis.escalation_rate)}</div>
            <div className="n">Every one carried a briefing packet.</div>
          </div>
          <div className="card">
            <div className="k">Held for approval</div>
            <div className="v">{pct(kpis.approval_rate)}</div>
            <div className="n">Above the agent's authority limit.</div>
          </div>
          <div className="card">
            <div className="k">Grounded answers</div>
            <div className="v">{pct(kpis.grounded_answer_rate)}</div>
            <div className="n">Policy claims citing an in-force document.</div>
          </div>
          <div className="card">
            <div className="k">Time to answer</div>
            <div className="v">{kpis.avg_latency_ms ?? "—"}ms</div>
            <div className="n">p90 {kpis.p90_latency_ms ?? "—"}ms, local warehouse.</div>
          </div>
        </div>
      </section>

      <section>
        <h3>Guardrails — the numbers that stop containment from lying</h3>
        <div className="cards">
          <div className="card guard">
            <div className="k">Gates not passed</div>
            <div className="v">{kpis.policy_gate_blocks ?? 0}</div>
            <div className="n">Identity, scope, grounding or authority stopped a reply.</div>
          </div>
          <div className="card guard">
            <div className="k">Credit issued</div>
            <div className="v">${(kpis.credit_issued_total ?? 0).toFixed(2)}</div>
            <div className="n">Inside the automated authority limit.</div>
          </div>
          <div className="card guard">
            <div className="k">Credit held</div>
            <div className="v">${(kpis.credit_held_for_approval ?? 0).toFixed(2)}</div>
            <div className="n">Sent to a supervisor rather than granted.</div>
          </div>
          <div className="card guard">
            <div className="k">Composer defects caught</div>
            <div className="v">{kpis.composer_defects_caught ?? 0}</div>
            <div className="n">Generated wording that introduced an unapproved figure.</div>
          </div>
        </div>
      </section>

      <section>
        <h3>Value model — argue with the inputs, not the output</h3>
        <div className="assumptions" style={{ marginBottom: 16 }}>
          {Object.entries(ASSUMPTION_LABELS).map(([key, label]) => (
            <label key={key}>
              <span className="k">{label}</span>
              <input
                value={edits[key] ?? String(kpis.assumptions[key])}
                onChange={(e) => setEdits({ ...edits, [key]: e.target.value })}
                onBlur={apply}
                onKeyDown={(e) => e.key === "Enter" && apply()}
              />
            </label>
          ))}
        </div>
        <div className="cards">
          <div className="card value">
            <div className="k">In-scope contacts</div>
            <div className="v">{(v.in_scope_contacts_monthly / 1000).toFixed(0)}k</div>
            <div className="n">Per month, MVP intent portfolio only.</div>
          </div>
          <div className="card value">
            <div className="k">Deflection value</div>
            <div className="v">{money(v.deflection_value_monthly)}</div>
            <div className="n">Monthly, at the containment observed here.</div>
          </div>
          <div className="card value">
            <div className="k">Handoff efficiency</div>
            <div className="v">{money(v.handoff_efficiency_value_monthly)}</div>
            <div className="n">Shorter human handle time on briefed transfers.</div>
          </div>
          <div className="card value">
            <div className="k">Net, annualised</div>
            <div className="v">{money(v.net_annualised)}</div>
            <div className="n">After {money(v.agent_run_cost_monthly)}/mo run cost.</div>
          </div>
        </div>
        <p className="lede" style={{ marginTop: 12, marginBottom: 0 }}>{v.note}</p>
      </section>

      {tree && (
        <>
          <section>
            <h3>North star</h3>
            <div className="callout">
              <strong>{tree.north_star.name}</strong> — {tree.north_star.baseline} today,{" "}
              {tree.north_star.target}. {tree.north_star.why}
            </div>
          </section>

          <section>
            <h3>What I would ask the sponsor to commit to</h3>
            <table>
              <thead>
                <tr>
                  <th>KPI</th>
                  <th>Baseline</th>
                  <th>Target</th>
                  <th>What in the design moves it</th>
                  <th>How it is instrumented</th>
                </tr>
              </thead>
              <tbody>
                {tree.commit.map((c) => (
                  <tr key={c.kpi}>
                    <td><strong>{c.kpi}</strong></td>
                    <td className="mono">{c.baseline}</td>
                    <td className="mono">{c.target}</td>
                    <td>{c.design_link}</td>
                    <td>{c.instrument}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section>
            <h3>What I would push back on</h3>
            <div className="stack">
              {tree.refuse_to_commit.map((r) => (
                <div className="callout warn" key={r.kpi}>
                  <strong>{r.kpi}</strong> — {r.why}
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
