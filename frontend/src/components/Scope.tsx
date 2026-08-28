import type { ScopePayload } from "../types";

const DISCOVERY = [
  {
    q: "Show me last quarter's contact reasons, ranked by volume and by handle time.",
    why: "The sponsor's brief has no denominator in it. Until we know the reason mix, 'a large share of servicing' is a feeling. This one table decides the intent portfolio.",
  },
  {
    q: "Which of those contacts do your agents already resolve, and which get transferred?",
    why: "Automating something the humans also fail at moves the failure, not the cost. Transfer rate by reason tells us where the process is broken rather than slow.",
  },
  {
    q: "What does a contact cost you, fully loaded, and who owns that number?",
    why: "If nobody owns it, there is no benefits case and no one to accept the result. Naming the owner in week one avoids a quarter-four argument.",
  },
  {
    q: "Where is the policy that governs each of these answers, and who approves changes to it?",
    why: "Retrieval quality is a content problem before it is a model problem. If the current policy lives in six places with three effective dates, that is the first workstream.",
  },
  {
    q: "What is your repeat-contact rate today, and can you join a contact to the one before it?",
    why: "Repeat rate is the guardrail that makes containment honest. If the data model cannot join contacts on a customer, we build that before we build the agent.",
  },
  {
    q: "What can a front-line agent do today without asking anyone, and what needs approval?",
    why: "The existing authority matrix is the agent's authority matrix. Inventing a new one invites a fight with risk that we lose.",
  },
  {
    q: "Which contact types would you be uncomfortable letting a machine handle at all?",
    why: "Asked early, this is a gift: it gives the sponsor a place to be conservative, and it hands us the routing rules for free.",
  },
  {
    q: "What happens to the people currently doing this work?",
    why: "Ask it out loud in week one. The contact-centre leadership will decide whether this project succeeds, and they can tell whether the question was avoided.",
  },
];

export function Scope({ scope }: { scope: ScopePayload | null }) {
  if (!scope) return <div className="sheet">Loading.</div>;

  const inScope = scope.portfolio.filter((p) => p.automation === "in");
  const covered = inScope.reduce((s, p) => s + p.volume_share, 0);

  return (
    <div className="sheet">
      <h2>Scope</h2>
      <p className="lede">
        The brief says the business wants to "reduce cost and improve customer
        experience" and has not pinned down what to move. So the first deliverable
        is not an architecture, it is a denominator: a ranked contact-reason mix,
        a cut line through it, and an explicit list of what we are choosing not to
        automate and why.
      </p>

      <section>
        <h3>
          Intent portfolio · {inScope.length} intents in the MVP ·{" "}
          {Math.round(covered * 100)}% of contact volume addressable
        </h3>
        <table>
          <thead>
            <tr>
              <th>Contact reason</th>
              <th>Volume</th>
              <th>Share</th>
              <th>MVP</th>
              <th>Why that call</th>
            </tr>
          </thead>
          <tbody>
            {scope.portfolio.map((p) => (
              <tr key={p.intent} className={p.automation === "in" ? "" : p.automation}>
                <td><strong>{p.intent}</strong></td>
                <td style={{ width: 90 }}>
                  <div className="bar">
                    <i style={{ width: `${(p.volume_share / 0.16) * 100}%` }} />
                  </div>
                </td>
                <td className="mono">{Math.round(p.volume_share * 100)}%</td>
                <td>
                  <span
                    className={`tag ${
                      p.automation === "in"
                        ? "pass"
                        : p.automation === "later"
                          ? "know"
                          : "block"
                    }`}
                  >
                    {p.automation === "in" ? "in" : p.automation === "later" ? "phase 2" : "out"}
                  </span>
                </td>
                <td>{p.rationale}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="callout warn" style={{ marginTop: 14 }}>
          Live troubleshooting is the largest single reason at 16% and it is
          deliberately not in the MVP. It needs device telemetry and a remote-action
          tool surface that do not exist yet, and starting there would mean six
          months before anything reaches a customer. The MVP takes 55% of volume
          using data that is already in the warehouse.
        </div>
      </section>

      <section>
        <h3>Discovery — the eight questions that decide the scope</h3>
        <div className="stack">
          {DISCOVERY.map((d) => (
            <div className="callout" key={d.q}>
              <strong>{d.q}</strong>
              <div style={{ marginTop: 4, color: "var(--ink-2)" }}>{d.why}</div>
            </div>
          ))}
        </div>
      </section>

      <div className="split">
        <section>
          <h3>Knowledge corpus and authority order</h3>
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Type</th>
                <th>In force</th>
              </tr>
            </thead>
            <tbody>
              {scope.corpus.map((d) => (
                <tr key={d.doc_id} className={d.status === "archived" ? "out" : ""}>
                  <td>
                    <span className="mono">{d.doc_id}</span>
                    <div style={{ color: "var(--ink-2)", fontSize: 12 }}>{d.title}</div>
                  </td>
                  <td>
                    <span
                      className={`tag ${
                        d.authority === 1 ? "pass" : d.authority === 2 ? "know" : "neutral"
                      }`}
                    >
                      {d.type.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="mono">
                    {d.status === "archived" ? "archived" : d.effective_date}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section>
          <h3>Tool surface</h3>
          <table>
            <thead>
              <tr>
                <th>Tool</th>
                <th>What it does</th>
              </tr>
            </thead>
            <tbody>
              {scope.tools.map((t) => (
                <tr key={t.name}>
                  <td className="mono">{t.name}</td>
                  <td>{t.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  );
}
