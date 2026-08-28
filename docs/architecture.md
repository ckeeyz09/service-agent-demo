# Architecture

## Target state

```
                       ┌──────────────────────────────────────┐
   Web · App · IVR ───▶│         Servicing orchestrator        │
   Voice · Messaging   │                                       │
                       │  scope gate → intent router → plan    │
                       │  → answer packet → composer           │
                       │  → grounding validator → disposition  │
                       └───┬───────────────┬──────────────┬────┘
                           │               │              │
              ┌────────────▼───┐   ┌───────▼──────┐   ┌───▼─────────────┐
              │  Tool surface  │   │  Retrieval   │   │ Control plane   │
              │ named queries  │   │ hybrid + re- │   │ identity · scope│
              │ bounded writes │   │ rank by      │   │ grounding ·     │
              └────────┬───────┘   │ authority &  │   │ action authority│
                       │           │ effective    │   └───┬─────────────┘
              ┌────────▼───────┐   │ date         │       │
              │   Snowflake    │   └───────┬──────┘       │
              │ customer · acct│           │              │
              │ invoice · case │   ┌───────▼──────┐   ┌───▼─────────────┐
              │ incident ·     │   │ Vector store │   │  Audit log &    │
              │ usage · adjmt  │   │ + BM25 index │   │  telemetry      │
              └────────────────┘   │ policy docs  │   │  every turn,    │
                                   │ case notes   │   │  every gate     │
                                   │ transcripts  │   └───┬─────────────┘
                                   └──────────────┘       │
                                                  ┌───────▼─────────────┐
                                                  │ CRM / case system   │
                                                  │ warm handoff packet │
                                                  └─────────────────────┘
```

The prototype in this repo implements every box except the vector store, which
is stubbed by an in-process BM25 index so the demo runs with no infrastructure.

## Six decisions worth defending

### 1. The model does not write SQL

Reads go through named, parameterised query methods with a fixed result
contract. The model chooses *which* capability to invoke and with what
arguments; it never composes the statement.

Text-to-SQL against a production warehouse is the fastest way to lose a
security review, and it makes cost and latency unbounded in a channel where
both are hard commitments. Named queries are cacheable, indexable, testable
and readable by the DBA who has to approve them. The trade is coverage: a new
question needs a new query. At MVP scope that is eight intents and a dozen
queries, which is a week, not a quarter.

### 2. Planning and policy are code; the model writes prose

The plan for each intent is Python. The gates are Python. What the model does
is turn an approved packet of verified statements into something a person
wants to read.

In servicing, the plan is where the legal exposure lives. A plan expressed as
code is diffable, unit-testable and provable to a risk committee. A plan
expressed as a prompt is a request. The fluency the customer actually
experiences is genuinely better from a model than from a template, so that is
where the model goes.

**This is an MVP position, not a permanent one.** Phase two keeps the gate
layer exactly as it is and lets a model plan the long-tail intents inside it,
with the gates as the safety envelope rather than the whole strategy. The
sequence matters: earn the right to loosen the plan by first proving the
envelope holds.

### 3. Retrieval reranks by authority and effective date

Policy outranks prior case notes, which outrank call transcripts. Superseded
documents stay indexed for audit but are never citable.

Transcripts are the largest and most fluent corpus in every servicing estate,
so naive similarity search grounds policy answers in something an agent said
on a call two years ago. Effective-dating matters just as much: the seeded
corpus contains a live billing policy and an archived version that contradicts
it on fee and credit limits. Without the gate, the agent waives fees under
rules that were withdrawn.

### 4. Writes are proposals, bounded by the existing authority matrix

Under $25 automated. Under $100 with supervisor approval. Formula-derived
credits computed in code. Retention and termination-fee concessions never.

These limits are not invented — they are the limits a front-line human already
works to. Reusing them means the risk conversation is about whether the agent
follows the rule, not about what the rule should be.

### 5. Escalation is a product surface, not a failure path

Every handoff carries a structured packet: verbatim utterance, verification
level, facts already retrieved, policies consulted, and why the agent stopped.

Roughly half the value in year one comes from contacts the agent does *not*
resolve. A human who receives context instead of a cold transfer saves two to
three minutes of handle time and the customer does not repeat themselves.
Designing the handoff as a deliverable is what makes a conservative scope
affordable.

### 6. Instrumentation is emitted by the answer path

Every KPI is computed from the turn record the agent produces while answering.
If a metric cannot be produced by the code path that produces the answer, the
agent is not designed to move it and it does not belong on a commitment list.

## Integration notes for a real estate

| Concern | Prototype | Production |
|---|---|---|
| Warehouse | SQLite behind a `Warehouse` protocol | Snowflake; same method signatures, same SQL text. Key-pair auth, dedicated role, read-only warehouse for reads |
| Freshness | Static seed | Balance and case status need sub-minute freshness — read from the operational store or a Snowflake stream, not a nightly mart |
| Retrieval | In-process BM25 | Hybrid: vector index for recall, BM25 for exact policy language, same authority rerank on top. Effective-date metadata is a content-ops requirement, not a model one |
| Writes | Local insert | Idempotency key per adjustment, reversal path, and the same approval workflow the supervisor already uses |
| Identity | Session-supplied evidence | Federate to the existing IDV service. The agent consumes a verification level; it never implements one |
| Channel | Web console | The orchestrator is channel-agnostic. Voice adds barge-in, latency budget and confirmation turns, and should follow text by a quarter |
| PII | Regex redaction on the audit path | Tokenisation at ingest, field-level policy in the warehouse, retention aligned to the existing contact-record schedule |
| Model | Composer only, optional | Same, plus per-intent model routing and a shadow-mode evaluation harness in CI |

## Rollout

**Weeks 1–3 · Discovery and cut line.** Contact-reason mix, cost per contact
with a named owner, policy content audit, repeat-contact joinability. Deliver
the intent portfolio and the KPI commitment set. Nothing is built yet.

**Weeks 4–9 · MVP build.** Eight intents, gate layer, handoff packet, golden
set. Weekly demo to the sponsor using this console.

**Weeks 10–13 · Shadow mode.** The agent answers every in-scope contact in
parallel with a human and nothing reaches a customer. Compare answers, tune
retrieval, grow the golden set from real disagreements. This is where the
grounded-answer rate gets honest.

**Weeks 14–18 · Assisted mode.** The agent drafts, a human sends. Measures
acceptance rate per intent, which is the best available predictor of
containment before you risk any.

**Week 19+ · Contained, staged by intent.** Start with the highest acceptance
rate and the lowest financial stakes — policy questions and case status —
then billing, then bounded writes. Each intent has its own go / no-go against
the guardrail metrics, and its own kill switch.

**Ongoing.** Golden set in CI. Weekly review of every escalation reason. The
long tail gets revisited at 90 days with real routing data instead of guesses.
