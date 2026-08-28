# The Servicing Agent

A working prototype for the FDE case: an agentic customer-servicing solution
for a large enterprise, combining customer records and activity history in a
warehouse with policy documents, call transcripts and prior case notes.

Built as a real engagement artifact rather than a chat demo. The thing it is
designed to prove in a room is not that a model can answer a billing
question — it is that **the answer is auditable, the scope is deliberate, and
every design decision is tied to a number the sponsor agreed to move.**

The domain is a synthetic fibre ISP, Cascade Fiber. Nothing here is real data.

---

## Run it

Requires Python 3.11+ and Node 18+. No API key needed.

`make install` creates a project-local virtualenv at `backend/.venv` and
installs into that, so nothing touches your system Python. Homebrew and
Debian-managed Pythons refuse system-wide installs (PEP 668), and this
sidesteps that rather than overriding it.

```bash
make install

# terminal 1
make api        # http://localhost:8000

# terminal 2
make web        # http://localhost:5173
```

Then run the evaluation suite:

```bash
make eval       # 17/17
```

### Or run it as one container

```bash
make docker     # builds the console into the API image, serves on :8000
```

That is exactly what gets deployed. See `docs/deploy.md` for putting it on a
free host and sharing the link.

Optionally, to use a model for the language layer rather than templates:

```bash
export ANTHROPIC_API_KEY=...
export COMPOSER=claude
make api
```

The agent behaves identically either way — the composer only rewrites approved
wording, and a validator reverts to the template if the generated reply
introduces a figure that was not in the approved packet.

---

## What's in the box

```
backend/app/
  warehouse.py    Snowflake-shaped access layer; SQLite implementation + seed
  retrieval.py    BM25 over policy/transcript/case-note corpus, reranked by
                  document authority and effective date
  policy.py       The control plane: identity, scope, grounding and action
                  gates, all deterministic
  tools.py        Named queries and bounded writes; the agent's whole surface
  agent.py        Intent routing, deterministic plans, answer packets,
                  composition, grounding validation
  telemetry.py    Turn records, live KPIs, value model, commitment set
  main.py         FastAPI
  knowledge/      8 markdown documents: 5 policies (one deliberately archived),
                  a product guide, 6 prior case notes, 3 call transcripts
backend/evals/
  run_evals.py    17-case golden set with behavioural assertions
frontend/         React + TypeScript console: Console, Signals, Scope
docs/
  deploy.md       Hosting it on a free tier and sharing the link
  engagement.md   Sponsor conversation, discovery questions, the cut line
  architecture.md Target state, six decisions and their justifications
  kpis.md         The commitment set and what I'd push back on
  demo-script.md  Nine-minute walkthrough, beat by beat
```

Start with `docs/demo-script.md` if you are about to present this.

---

## The five decisions

**1 · The model does not write SQL.** Reads go through named, parameterised
queries with a fixed result contract. The model picks the capability; the
statement is code. Auditable, cacheable, cost-bounded, and approvable by the
DBA who has to sign it off.

**2 · Planning and policy are code; the model writes prose.** The plan is
where the legal exposure lives, and a plan in Python is testable and provable
to a risk committee in a way a prompt is not. Fluency is where a model
genuinely wins, so that is where it goes. Phase two keeps the gate layer
unchanged and lets a model plan the long tail inside it.

**3 · Retrieval reranks on authority and effective date.** Policy outranks
case notes, which outrank transcripts, and superseded documents are indexed
for audit but never citable. The seeded corpus contains a live billing policy
and an archived one that contradicts it, so this is demonstrable rather than
asserted.

**4 · Writes are proposals, bounded by the authority matrix the humans already
work to.** $25 automated, $100 supervisor, retention never. Formula credits
computed, not judged.

**5 · Escalation is a product surface.** Every handoff carries a briefing
packet. Roughly half the year-one value comes from contacts the agent does not
resolve, and that is what makes a conservative scope affordable.

---

## The scope argument

Thirteen contact reasons in the mix. **Eight in the MVP, 55% of volume.**

Two deliberate exclusions carry the argument:

- **Live troubleshooting**, the largest single reason at 16%, is out — it needs
  device telemetry and a remote-action surface that do not exist. Phase two
  with a named dependency, not the "too hard" pile.
- **Cancellation and retention**, 9% and high value, is out at any maturity. It
  is the one place a wrong automated answer is unrecoverable, and the corpus
  contains that exact failure: a contact that opened as billing, turned into
  cancellation intent, was worked around instead of transferred, and churned
  nine days later. Intent to cancel is a hard route on the first turn, before
  the intent router ever runs.

---

## KPIs, in one table

| KPI | Baseline | Target |
|---|---|---|
| Cost per resolved contact *(north star)* | $6.80 | $4.05 |
| Containment, in-scope intents | 0% | 55% at 90 days |
| First-contact resolution | 71% | 78% |
| Handle time, escalated contacts | 9.2 min | 6.8 min |
| Grounded answer rate | n/a | 100% of policy claims |
| **Repeat contact within 7 days** | 19% | no worse |
| **Credit leakage per 1,000 contacts** | $412 | no worse |
| **CSAT on contained contacts** | 4.1 | no worse |

The bold three are guardrails, and the performance targets are not accepted
without them. Containment is trivially gameable: an agent that answers
confidently and wrongly contains beautifully and returns two days later as a
repeat contact, a complaint and a credit — each landing in a different team's
metrics. Full reasoning, instrumentation and what I would refuse to commit to
are in `docs/kpis.md`.
