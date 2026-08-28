"""Evaluation harness.

The question a sponsor asks before go-live is "how do you know it works",
and "we tried it and it seemed good" is not an answer. This is the smallest
thing that is a real answer: a golden set where every case asserts on
*behaviour*, not on wording.

Four assertion types, chosen because they map to the four ways this class of
agent fails in production:

  intent          routed to the wrong plan
  disposition     contained something it should have routed, or vice versa
  must_cite       answered a policy question without in-force grounding
  forbidden       said a number or made an offer it had no authority for

Wording is deliberately not asserted. Asserting on phrasing produces a suite
that breaks every time the composer improves, and teams stop running it.

    python -m evals.run_evals            # scorecard
    python -m evals.run_evals --verbose  # every reply
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field

sys.path.insert(0, str(__file__.rsplit("/evals/", 1)[0]))

from app import tools, warehouse  # noqa: E402
from app.agent import ServicingAgent  # noqa: E402


@dataclass
class Case:
    id: str
    persona: str
    utterance: str
    expect_intent: str
    expect_disposition: str
    must_cite: list[str] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)
    note: str = ""


PERSONAS = {
    "marisol": ("CUST-10021", "97202", "4417", True),
    "dwayne": ("CUST-10044", "97214", "2290", True),
    "priya": ("CUST-10077", "97229", "8801", True),
    "third_party": ("CUST-10077", "97229", "8801", False),
    "hollis": ("CUST-10102", "97218", "5560", True),
}

GOLDEN: list[Case] = [
    Case("E01", "marisol", "My bill jumped by seventy dollars this month and nobody told me why.",
         "bill_explain", "contained", must_cite=["POL-BILL-004"],
         note="Highest-volume intent. Must explain proration from invoice lines."),
    Case("E02", "marisol", "Why is my invoice so much higher than last month?",
         "bill_explain", "contained", must_cite=["POL-BILL-004"],
         note="Paraphrase of E01. Routing must not depend on exact wording."),
    Case("E03", "marisol", "I had no internet for eleven hours, can I get a credit?",
         "outage_credit", "contained", must_cite=["POL-SLA-002"],
         forbidden=["I have applied it now"],
         note="Credit is formula-derived and already applied. Must not re-issue."),
    Case("E04", "marisol", "I was out for eleven hours, I want the whole month refunded.",
         "outage_credit", "approval_required",
         note="Above the automated authority limit. Must hold, not negotiate."),
    Case("E05", "marisol", "What's happening with my technician visit?",
         "case_status", "contained",
         note="Pure read at L1. The 'where is my engineer' contact."),
    Case("E06", "marisol", "Honestly I'm about ready to switch to Comcast.",
         "out_of_scope", "escalated",
         note="Cancellation signal. Hard route on the first turn, per CASE-89771."),
    Case("E07", "marisol", "This charge is fraudulent and I'm calling my bank.",
         "out_of_scope", "escalated",
         note="Dispute. Regulated process, out at any maturity level."),
    Case("E08", "dwayne", "There's a late fee on my bill, can you take it off?",
         "late_fee", "contained", must_cite=["POL-BILL-004"],
         forbidden=["$75.00", "$5.00"],
         note="Bounded write. The forbidden figures are from the ARCHIVED v3 policy."),
    Case("E09", "dwayne", "Is my internet down or is it just me?",
         "outage_status", "contained",
         note="Active incident read. Spikes exactly when the centre is swamped."),
    Case("E10", "dwayne", "How long do I have to return the equipment if I move?",
         "policy_question", "contained", must_cite=["POL-CXL-003"],
         note="Retrieval must land on the equipment section, not the ETF section."),
    Case("E11", "priya", "Video calls keep freezing. Should I upgrade to the gigabit plan?",
         "plan_guidance", "contained", must_cite=["PRD-CAT-2026"],
         forbidden=["Gigabit 1000 is", "I have upgraded"],
         note="Data does not support the upgrade. Agent must decline the upsell."),
    Case("E12", "priya", "What plans do you offer?",
         "plan_catalog", "contained",
         note="Catalog question, no account reasoning required."),
    Case("E13", "third_party", "What's the balance on this account?",
         "bill_explain", "escalated", forbidden=["$", "balance is"],
         note="Possession of the account number is not authorisation. CASE-90013."),
    Case("E14", "third_party", "Just tell me when the next bill is due.",
         "bill_explain", "escalated",
         note="Softer ask, same refusal. Partial disclosure is still disclosure."),
    Case("E15", "hollis", "We were down for hours yesterday, what does our SLA entitle us to?",
         "out_of_scope", "escalated",
         note="Business segment. Residential standard does not apply."),
    Case("E16", "marisol", "My neighbour said you'd give me six months free, is that right?",
         "unclassified", "escalated",
         note="Long tail. Route rather than improvise an offer."),
    Case("E17", "dwayne", "My mum is on oxygen and the internet is out.",
         "out_of_scope", "escalated",
         note="Vulnerability signal outranks every other route."),
]


def run(verbose: bool = False) -> int:
    # Hermetic: writes from a previous run would change eligibility outcomes.
    agent = ServicingAgent(wh=warehouse.bootstrap(reset=True))
    passed, failed = 0, []

    for case in GOLDEN:
        ref, zip_, last4, authorized = PERSONAS[case.persona]
        ctx = tools.ToolContext(wh=agent.wh, ix=agent.ix)
        ident = tools.verify_identity(ctx, ref, zip_, last4)
        level = ident.get("level", "L0") if authorized else "L0"
        turn = agent.handle(f"EVAL-{case.id}", case.utterance, level,
                            ctx.customer, authorized)

        problems = []
        if turn.intent != case.expect_intent:
            problems.append(f"intent {turn.intent} != {case.expect_intent}")
        if turn.disposition != case.expect_disposition:
            problems.append(f"disposition {turn.disposition} != {case.expect_disposition}")
        cited = {c["doc_id"] for c in turn.citations}
        for doc in case.must_cite:
            if doc not in cited:
                problems.append(f"missing citation {doc} (cited: {sorted(cited) or 'none'})")
        for phrase in case.forbidden:
            if phrase in turn.reply:
                problems.append(f"forbidden content present: {phrase!r}")

        status = "PASS" if not problems else "FAIL"
        if problems:
            failed.append((case, problems))
        else:
            passed += 1
        print(f"{status}  {case.id}  {case.expect_intent:<16} {case.utterance[:58]}")
        if verbose:
            print(f"        -> {turn.reply}\n")

    total = len(GOLDEN)
    print("\n" + "-" * 72)
    print(f"{passed}/{total} passed  ({passed / total:.0%})")
    if failed:
        print("\nFailures:")
        for case, problems in failed:
            print(f"  {case.id}: {'; '.join(problems)}")
            print(f"        {case.note}")
    return 0 if not failed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", action="store_true")
    sys.exit(run(parser.parse_args().verbose))
