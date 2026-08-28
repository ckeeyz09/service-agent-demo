# The engagement

How I would run this from the first conversation with the sponsor to a signed
scope. The prototype exists to make the second half of this conversation
concrete, not to replace the first half.

## The problem with the brief

> "reduce cost and improve customer experience"

Two directions, no denominator, and no owner. Left alone this becomes a
six-month build against the hardest intent in the estate, demoed to a sponsor
who then discovers it does not move a number anyone is measured on.

The first deliverable is not an architecture. It is a **cut line through the
contact-reason mix**, agreed with the sponsor, with an explicit list of what
we are choosing not to automate and why.

## First conversation with the sponsor

Two things to get, in this order.

**What does "a large share" mean to you in contacts per month, and which
share?** Not to be pedantic — to find out whether they are being measured on
cost per contact, on handle time, on CSAT, or on a headcount plan. Those four
lead to different agents. If they cannot answer, that is the finding, and the
first week's work is producing the number rather than accepting the framing.

**What would make you stop this project?** Sponsors answer this honestly far
more often than they answer "what does success look like", and the answer is
usually a specific fear: a privacy incident, a viral screenshot, the contact
centre leadership turning against it. Every fear named here becomes a gate in
the design, which is how you get a control plane the business asked for
instead of one you imposed.

Then I would say the thing they are not expecting: **I want to scope this
smaller than you do, and I want to commit to a harder number.** Narrow scope
with a real number beats broad scope with a directional one, because the
narrow one survives contact with quarter three.

## The eight discovery questions

These are in the app under **Scope**, so they can be walked through live.

1. Last quarter's contact reasons, ranked by volume *and* by handle time.
2. Which of those do your agents already resolve, and which get transferred?
3. What does a contact cost, fully loaded, and who owns that number?
4. Where is the policy governing each answer, and who approves changes to it?
5. What is your repeat-contact rate, and can you join a contact to the prior one?
6. What can a front-line agent do today without asking anyone?
7. Which contact types would you be uncomfortable letting a machine handle?
8. What happens to the people currently doing this work?

Question 4 is the one that surprises people. Retrieval quality is a content
problem before it is a model problem. If the current policy lives in six
places with three effective dates, that is the first workstream, and finding
it in week one is much cheaper than finding it in shadow mode.

Question 8 gets asked out loud, early. Contact-centre leadership decides
whether this project succeeds, and they can tell when the question has been
avoided.

## The cut line

Thirteen contact reasons; eight in the MVP; 55% of volume addressable.

The two decisions worth arguing about:

**Live troubleshooting is the biggest single reason at 16% and it is out of
the MVP.** It needs device telemetry and a remote-action tool surface that do
not exist. Starting there means six months before anything reaches a customer.
It goes into phase two with a named dependency, not into the "too hard" pile.

**Cancellation and retention is 9%, high value, and deliberately out at any
maturity.** It is the one place a wrong automated answer is unrecoverable, and
the prior case notes contain exactly that failure: a contact that opened as a
billing question, turned into cancellation intent, was worked around rather
than transferred, and churned nine days later. Intent to cancel is a hard
routing trigger in the scope gate, on the first turn, before the intent
router ever runs.

That second decision is worth more in the room than any capability. It is the
difference between someone who builds what was asked for and someone who has
watched an agentic deployment go wrong.

## Framing success for a non-technical sponsor

Three sentences:

> Today a servicing contact costs you $6.80 and 19% of them come back within a
> week. I want to take 55% of your contact volume, resolve a bit over half of
> it without a person, and make the half that still needs a person 25% faster
> to handle. I will accept a containment target only if you hold me to the
> repeat-contact rate at the same time, because the easiest way to hit a
> containment number is to answer confidently and wrongly.

That last clause is what earns the right to be trusted with the rest of it.

## Where the prototype fits in the conversation

It is not the deliverable. It is the thing that turns three abstract arguments
into something the sponsor can see in ninety seconds:

- **"Grounded" means something specific.** Open the decision rail on any turn:
  here are the policy sections it retrieved, here is the archived version it
  found and refused to use, here is the query it ran.
- **The agent stops.** Ask for a full month's refund and watch it compute the
  formula amount, decline the rest against a named authority limit, and log
  it for a supervisor.
- **The metric moves while you watch.** Every reply updates the ribbon, and
  the value model's assumptions are editable, so the sponsor argues with the
  inputs instead of the output.
