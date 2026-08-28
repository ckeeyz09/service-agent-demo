# KPIs

The follow-up probe: *what specific KPIs would you push the sponsor to commit
to, and how would you tie the agent's design to moving them?*

## North star

**Cost per resolved contact.** $6.80 today, $4.05 by end of quarter two.

It is the only measure that cannot be gamed by moving work sideways.
Deflection that produces a repeat contact does not move it. Faster handling
that lowers CSAT and drives a complaint does not move it. Anything that
genuinely helps does.

## What I would ask the sponsor to commit to

Seven. Four are performance, three are guardrails, and I would not accept the
performance targets without the guardrail floors attached.

| KPI | Baseline | Target | What in the design moves it | How it is instrumented |
|---|---|---|---|---|
| Containment, in-scope intents | 0% | 55% at 90 days, 70% at 180 | Eight-intent portfolio chosen by contact-reason volume, each with a deterministic plan and a tested exit | Disposition on the final turn of a session |
| First-contact resolution | 71% | 78% | Warehouse reads happen before the reply, so the agent answers with the account in front of it rather than asking for it | Contained sessions with no follow-up within 72 hours |
| Handle time, escalated contacts | 9.2 min | 6.8 min | Every handoff carries a briefing packet: verbatim, verification level, facts gathered, policies consulted, why it stopped | AHT on cases with an attached `handoff_id` vs without |
| Grounded answer rate | n/a | 100% of policy claims cite an in-force document | Grounding gate refuses rather than answers when retrieval is weak or only transcript-level evidence exists | Citation count on contained turns making a policy claim |
| **Repeat contact within 7 days** | 19% | no worse than 19% | Guardrail. Authority-ranked, effective-dated retrieval exists to stop confident wrong answers, which is what drives repeats | Join agent sessions to subsequent contacts on `customer_id` |
| **Credit leakage per 1,000 contacts** | $412 | no worse than baseline | Guardrail. Authority matrix in code: $25 automated, $100 supervisor, retention never. Formula credits computed, not judged | Sum of adjustments where `issued_by = servicing_agent` |
| **CSAT on contained contacts** | 4.1 / 5 | no worse than 4.1 | Guardrail. Scope gate routes cancellation, disputes and vulnerability signals to people on the first turn | Post-contact survey, segmented by disposition |

## Why the guardrails are non-negotiable

Containment is trivially gameable. An agent that answers confidently and
wrongly contains beautifully, and shows up two days later as a repeat contact,
a complaint and a credit. Every one of those lands in a different team's
metrics, which is exactly why the sponsor will not see it in their dashboard
until quarter three.

So the ask is a paired commitment. A containment target is accepted only
alongside a repeat-contact floor and a credit-leakage floor, reviewed
together, weekly, by intent. If containment rises while repeats rise, the
release is rolled back — and the mechanism for that is per-intent, because it
is almost never all eight going wrong at once.

## What I would push back on

**Headcount reduction.** Wrong instrument at MVP. It converts every operational
conversation into a political one, and it makes the contact-centre leadership
— the people whose cooperation the project needs — the losing party in week
one. Commit to cost per resolved contact, and let the workforce plan follow
the evidence in quarter three once the guardrails have held for a full quarter.

**A blanket deflection percentage across all contacts.** It invites the agent
to contain contacts it should route. Scope the denominator to the intent
portfolio or the number lies. "70% deflection" against all contacts and "70%
containment of the eight intents we chose" differ by a factor of two, and only
one of them is a commitment anyone can keep.

**CSAT as a headline improvement target.** It is a guardrail here, not a goal.
CSAT on servicing contacts is dominated by whether the underlying problem got
fixed, and much of that is outside the agent's reach. Promising to raise it
sets up a failure that has nothing to do with the agent's quality.

## Leading indicators, tracked before containment exists

During shadow and assisted mode there is no containment number yet, so these
carry the programme:

- **Draft acceptance rate per intent** in assisted mode. The best available
  predictor of containment before you risk any.
- **Grounding gate refusal rate.** Falling refusals across weeks means the
  content is improving. Persistent refusals on one intent means that intent's
  policy is not fit to retrieve against, which is a content workstream, not a
  model one.
- **Golden set pass rate in CI.** 17 cases at MVP, grown from every real
  disagreement found in shadow mode.
- **Escalation reason mix.** Reviewed weekly. A reason that keeps recurring is
  either a missing intent or a missing tool, and it is how the phase-two
  backlog gets written from evidence.

## Instrumentation principle

Every metric above is computed from the turn record the agent emits while
answering — see `backend/app/telemetry.py`. Nothing is derived from a
separate analytics pipeline that can drift from the behaviour it describes.

The test applied to every proposed KPI: *can this be produced by the code path
that produces the answer?* If not, the agent is not designed to move it, and
it does not go on the commitment list.
