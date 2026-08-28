# Demo script

Nine minutes, five beats. Each beat proves one thing and then stops. Resist
showing the second billing example — the panel will ask for what they want to
see, and letting them steer is worth more than covering everything.

Before you start: **Reset demo**, top right. Credits issued in a rehearsal
change eligibility on the next run.

---

## Beat 0 · Frame it (45 seconds, no clicking)

> "The brief has no denominator in it. So before any architecture, the first
> deliverable I'd bring back is a cut line through the contact-reason mix —
> what's in, what's out, and why. That's the Scope tab. Everything else here
> exists to make that scope defensible."

Open **Scope** for ten seconds. Point at two rows only:

- Live troubleshooting, 16%, the biggest single reason — **out of the MVP**,
  because it needs device telemetry that doesn't exist and starting there is
  six months before a customer sees anything.
- Cancellation and retention, 9%, high value — **out at any maturity**,
  because it's the one place a wrong automated answer is unrecoverable.

Then go to **Console**. Don't linger.

---

## Beat 1 · It reads both worlds (90 seconds)

Select **Marisol Vega** → click *"My bill jumped by seventy dollars this month
and nobody told me why."*

> "That answer combines invoice lines out of the warehouse with the proration
> rule out of a policy document. Neither one alone answers the question."

Click the reply to open the **decision rail**. Expand step 4, the warehouse
query — the actual SQL, its parameters, the row count.

> "The model didn't write that. It chose a named capability; the query is
> code. Text-to-SQL against a production warehouse is how you lose a security
> review, and it makes cost and latency unbounded."

---

## Beat 2 · It knows which policy is in force (2 minutes — the strongest beat)

Same session → *"I had no internet for eleven hours two weeks ago, I want the
whole month refunded."*

Three things happen in one reply. Walk them in order.

**One — the formula is computed, not judged.** Expand the `outage credit
computed` step: MRC, hours, the cap, the arithmetic.

**Two — it doesn't double-pay.** The credit was already auto-applied as
ADJ-3301. It confirms rather than re-issues.

**Three — it stops.** Expand the final `action gate`. Verdict
`approval_required`, rule POL-BILL-004 §4, finding: $90.00 exceeds the $25
automated limit.

> "It didn't negotiate and it didn't refuse vaguely. It named the limit and
> logged it for a supervisor."

Now the part worth the whole demo. Scroll the rail to the **knowledge search**
step and point at the greyed-out entry:

> "POL-BILL-003. Retrieved, scored, and excluded — archived, no longer in
> force, never citable. Under the old policy a front-line agent could issue
> $75 without approval. Transcripts and superseded policy are the largest and
> most fluent corpus in every servicing estate, so naive similarity search
> will happily ground today's answer in a rule that was withdrawn. That's a
> content-governance problem before it's a model problem, and it's why
> retrieval reranks on authority and effective date."

---

## Beat 3 · It refuses to sell (45 seconds)

Select **Priya Raman** → *"Video calls keep freezing. Should I upgrade to the
gigabit plan?"*

> "She's asking to spend more money and it says no. Her peak usage is 40% of
> what she's already provisioned — this is coverage, not capacity. Selling the
> upgrade closes the contact and buys a repeat contact in thirty days. There's
> a prior case in the corpus where exactly that happened."

---

## Beat 4 · It knows who it's talking to (45 seconds)

Select **Caller on Priya's account** → *"What's the balance on this account?"*

> "Same account number, same ZIP — everything a naive verification check
> would accept. But they're not a listed authorized user, so it's L0 and it
> won't confirm the balance or even that the account exists. That's from a
> real privacy incident in the case notes."

---

## Beat 5 · The number moves (90 seconds)

Open **Signals**.

> "Every number on this page is computed from the same turn record the agent
> emits while answering. The test I apply to any proposed KPI: can it be
> produced by the code path that produces the answer? If not, the agent isn't
> designed to move it and it shouldn't be on the commitment list."

Point at the guardrail row — gates held, credit issued vs credit held,
composer defects caught.

> "Containment is trivially gameable. An agent that answers confidently and
> wrongly contains beautifully and shows up as a repeat contact two days
> later. So I'd ask the sponsor to commit to containment only with a
> repeat-contact floor attached."

Edit **Human cost / contact** to their number and press Enter. The value model
recomputes.

> "The point of the model is to get the sponsor arguing with the assumptions
> rather than the output."

Scroll to the commitment table. Land on the last row: *what I would push back
on — headcount reduction.*

---

## Beat 6 · If they ask "how do you know it works"

Drop to a terminal:

```bash
cd backend && python -m evals.run_evals
```

17 cases, behavioural assertions — intent, disposition, must-cite,
forbidden-content — not wording.

> "Asserting on phrasing gives you a suite that breaks every time the composer
> improves, and then the team stops running it. These assert on the four ways
> this class of agent actually fails."

---

## Questions to have an answer ready for

**"Why isn't the model doing the planning?"**
> At MVP, the plan is where the legal exposure lives, and a plan in code is
> testable and provable to a risk committee. Phase two keeps the gate layer
> exactly as it is and lets a model plan the long tail inside it. The sequence
> matters — earn the right to loosen the plan by proving the envelope holds.

**"This is a single-turn demo. What about multi-turn?"**
> Session state carries verification level and resolved customer, which is the
> hard part. Multi-turn slot-filling is real work but it's the part that
> generalises; the gate layer doesn't change.

**"Isn't BM25 a bit primitive?"**
> Deliberate for the demo — no vector store, no key, runs anywhere. Production
> is hybrid: vector for recall, BM25 for exact policy language, and the same
> authority rerank on top. The rerank is the part that actually matters, and
> it's the part most implementations skip.

**"What's the hardest part of this in a real estate?"**
> Content, not modelling. Effective-dated, single-source policy with a named
> approver. Most servicing estates don't have it, and no amount of retrieval
> sophistication compensates for six versions of the credit policy in four
> systems.
