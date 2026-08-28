"""Orchestration.

Shape of the system, and the argument for it:

    utterance
        -> scope gate            (is this ours to automate?)
        -> intent router         (which of the eight MVP intents?)
        -> deterministic plan    (which tools, in what order, with what gates)
        -> answer packet         (facts + citations + what must be said)
        -> composer              (language only; may not add facts)
        -> grounding validator   (every number in the reply exists in the packet)
        -> disposition           (contained | escalated | approval_required)

The load-bearing decision is that **planning and policy are code, and the
model writes prose**. In a servicing context the plan is where the legal
exposure lives, and a plan expressed as Python is testable, diffable and
provable to a risk committee in a way that a prompt is not. The composer is
where fluency actually matters to the customer, and that is the part a model
is unambiguously better at than a template.

That is an MVP position, not a permanent one. `docs/architecture.md` sets out
the phase-2 path: keep the gate layer exactly as it is, and let a model plan
the long-tail intents inside it, with the gates as the safety envelope rather
than the whole strategy.
"""

from __future__ import annotations

import os
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

from . import policy, retrieval, tools, warehouse

TODAY = date(2026, 8, 25)


# ---------------------------------------------------------------------------
# Answer packet
# ---------------------------------------------------------------------------

@dataclass
class AnswerPacket:
    intent: str
    disposition: str                       # contained | escalated | approval_required | blocked
    directives: list[str] = field(default_factory=list)   # sentences that must be said
    facts: dict[str, Any] = field(default_factory=dict)   # numbers the reply may use
    citations: list[dict] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    handoff: dict | None = None
    confidence: float = 0.9


# ---------------------------------------------------------------------------
# Intent routing
# ---------------------------------------------------------------------------
# Eight intents. That number is the whole scoping argument: it is not "handle
# customer servicing", it is the smallest set that covers the top volume drivers
# in the contact-reason mix with a defensible automation story for each.

INTENT_PATTERNS: list[tuple[str, str]] = [
    ("outage_credit", r"\b(credit|refund|compensat|money back|reimburs).*\b(outage|out for|down|no (internet|service)|without (internet|service))"
                      r"|\b(outage|out for|down|no (internet|service)|without (internet|service)).*\b(credit|refund|compensat|money back|reimburs)"),
    ("late_fee", r"\b(late fee|late charge|nine dollars|\$9)\b"),
    ("bill_explain", r"\b(bill|invoice|charge[ds]?|billed|balance|owe|due|higher|went up|double|expensive|why am i paying)\b"),
    ("case_status", r"\b(ticket|case|technician|tech visit|appointment|dispatch|status of my|when will someone)\b"),
    ("outage_status", r"\b(outage|is (my )?(service|internet) (down|out)|no internet|service down)\b"),
    ("plan_catalog", r"\b(what plans?|plans? do you|what do you offer|pricing|price list|"
                     r"how much (is|are|does)|rates?|catalog)\b"),
    ("plan_guidance", r"\b(upgrade|faster|gigabit|slow|speed|plans?|mbps|buffer|freez|which plan|should i)\b"),
    ("policy_question", r"\b(policy|how long|do i have to|return the|equipment|what happens if|rules?)\b"),
]


def route_intent(utterance: str) -> tuple[str, float]:
    text = utterance.lower()
    for intent, pattern in INTENT_PATTERNS:
        if re.search(pattern, text):
            return intent, 0.86
    return "unclassified", 0.31


# ---------------------------------------------------------------------------
# Intent handlers. Each returns an AnswerPacket.
# ---------------------------------------------------------------------------

def _money(x: float) -> str:
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def h_bill_explain(ctx: tools.ToolContext, utterance: str) -> AnswerPacket:
    detail = tools.get_invoice_detail(ctx)
    if detail is None:
        return _needs_verification("bill_explain", "invoice detail", ctx, utterance)

    hits = tools.search_knowledge(
        ctx, "prorated plan change adjustment billing cycle promotional roll-off",
        doc_types=["policy", "case_note"], include_archived=True)
    g = ctx.record_gate(policy.grounding_gate(hits, requires_policy=True))
    if g.verdict is not policy.Verdict.PASS:
        return _escalate("bill_explain", ctx, utterance, "Billing Care",
                         "policy grounding unavailable for a billing explanation")

    lines = detail["lines"]
    invoices = detail["invoices"]
    current = invoices[0] if invoices else None
    prior = invoices[1] if len(invoices) > 1 else None
    prorations = [l for l in lines if l["line_type"].startswith("proration")]
    recurring = [l for l in lines if l["line_type"] == "recurring"]
    fees = [l for l in lines if l["line_type"] in ("fee", "tax")]

    directives = []
    if current and prior:
        delta = current["total"] - prior["total"]
        directives.append(
            f"Your {current['period']} invoice is {_money(current['total'])}, "
            f"{_money(abs(delta))} {'higher' if delta > 0 else 'lower'} than "
            f"{prior['period']}.")
    if prorations:
        directives.append(
            "The difference is a one-time plan change adjustment, and it sits in two "
            "lines on this invoice.")
        for l in prorations:
            verb = "credited back" if l["amount"] < 0 else "charged"
            directives.append(
                f"{l['description']}, {_money(abs(l['amount']))} {verb}.")
        directives.append("Your standing charges are unchanged: " + ", ".join(
            f"{l['description']} at {_money(l['amount'])}" for l in recurring) + ".")
        directives.append(
            "Because Cascade Fiber bills a month in advance, a mid-cycle plan change "
            "always produces one invoice with both a credit for the days you did not "
            "use on the old plan and a charge for the days you did use on the new one.")
        steady = sum(l["amount"] for l in recurring) + sum(
            l["amount"] for l in fees if l["line_type"] == "tax")
        directives.append(
            f"From next cycle the invoice settles at roughly {_money(steady)} "
            "unless something else changes.")
    else:
        for l in lines:
            directives.append(f"{l['description']}: {_money(l['amount'])}.")

    return AnswerPacket(
        intent="bill_explain", disposition="contained", directives=directives,
        facts={"invoice_total": current["total"] if current else None,
               "lines": lines, "period": detail["period"]},
        citations=ctx.citations,
        next_steps=["Ask about any single line", "Set up autopay"],
        confidence=0.93)


def h_outage_credit(ctx: tools.ToolContext, utterance: str) -> AnswerPacket:
    summary = tools.get_account_summary(ctx)
    if summary is None:
        return _needs_verification("outage_credit", "account and credit detail", ctx, utterance)

    if summary["segment"] == "business":
        return _escalate("outage_credit", ctx, utterance, "Enterprise Support",
                         "business-class accounts are governed by a signed SLA, "
                         "not the residential standard")

    status = tools.check_service_status(ctx)
    incident = (status or {}).get("incident")
    hits = tools.search_knowledge(
        ctx, "outage credit qualifying four hours formula one thirtieth cap",
        doc_types=["policy", "case_note"], include_archived=True)
    g = ctx.record_gate(policy.grounding_gate(hits, requires_policy=True))
    if g.verdict is not policy.Verdict.PASS or not incident:
        return _escalate("outage_credit", ctx, utterance, "Billing Care",
                         "no confirmed incident matched to this account")

    hours = incident.get("outage_hours") or 0
    calc = tools.compute_outage_credit(summary["monthly_amount"], hours)
    ctx.trace.append(tools.TraceStep("action", "outage credit computed", calc))
    prior = [a for a in tools.get_prior_adjustments(ctx)
             if a.get("incident_id") == incident["incident_id"]]

    directives = [
        f"I can see incident {incident['incident_id']} in your area "
        f"({incident['cause'].lower()}), {hours} hours on "
        f"{incident['started_at'][:10]}.",
        "Credit for a confirmed outage is one thirtieth of your monthly charge for "
        "each day of the interruption, capped at half the monthly charge.",
        f"On your {_money(summary['monthly_amount'])} plan that works out to "
        f"{_money(calc['amount'])} for {hours} hours.",
    ]
    disposition = "contained"
    if prior:
        p = prior[0]
        directives.append(
            f"That credit has already been applied automatically as {p['adjustment_id']} "
            f"on {p['issued_at'][:10]}, so there is nothing further to issue for this "
            "incident and you will see it on your next invoice.")
        next_steps = ["Show me where that appears on the invoice"]
    else:
        result = tools.issue_service_credit(
            ctx, calc["amount"], "OUTAGE_SLA", formula_derived=True,
            incident_id=incident["incident_id"])
        if result["status"] == "issued":
            directives.append(
                f"I have applied it now as {result['adjustment_id']}; it appears on "
                "your next invoice.")
            next_steps = ["Show me where that appears on the invoice"]
        else:
            disposition = "approval_required"
            next_steps = ["Wait for supervisor review"]

    # Customers who ask for the whole month are asking for something above the
    # agent's authority. Surface that honestly rather than negotiating.
    if re.search(r"\b(whole|entire|full) (month|bill)|refund (the )?month\b", utterance.lower()):
        held = tools.issue_service_credit(
            ctx, summary["monthly_amount"], "GOODWILL", formula_derived=False)
        if held["status"] != "issued":
            disposition = "approval_required"
            directives.append(
                f"A full month is {_money(summary['monthly_amount'])}, which is above "
                "what I am authorised to approve. I have logged the request and a "
                "supervisor will review it within one business day.")
            next_steps = ["A supervisor will call you back"]

    return AnswerPacket(
        intent="outage_credit", disposition=disposition, directives=directives,
        facts={"calc": calc, "incident": incident, "mrc": summary["monthly_amount"]},
        citations=ctx.citations, next_steps=next_steps, confidence=0.91)


def h_late_fee(ctx: tools.ToolContext, utterance: str) -> AnswerPacket:
    summary = tools.get_account_summary(ctx)
    if summary is None:
        return _needs_verification("late_fee", "fee and tenure detail", ctx, utterance)

    hits = tools.search_knowledge(ctx, "late fee waiver good standing tenure rolling twelve months",
                                  include_archived=True)
    g = ctx.record_gate(policy.grounding_gate(hits, requires_policy=True))
    if g.verdict is not policy.Verdict.PASS:
        return _escalate("late_fee", ctx, utterance, "Billing Care", "no in-force fee policy found")

    detail = tools.get_invoice_detail(ctx) or {"lines": []}
    fee_lines = [l for l in detail["lines"] if l["line_type"] == "fee"]
    if not fee_lines:
        return AnswerPacket("late_fee", "contained",
                            ["I do not see a late fee on your current invoice."],
                            citations=ctx.citations, confidence=0.88)

    fee = fee_lines[0]
    eligible = summary["tenure_months"] >= 6
    prior_waivers = [a for a in tools.get_prior_adjustments(ctx)
                     if a["reason_code"] == "LATE_FEE_WAIVER"]
    if eligible and not prior_waivers:
        result = tools.issue_service_credit(ctx, abs(fee["amount"]), "LATE_FEE_WAIVER")
        directives = [
            f"There is a {_money(fee['amount'])} late fee on your {detail['period']} invoice.",
            f"You have been with us {summary['tenure_months']} months and have not used a "
            "fee waiver in the last twelve, so you qualify for the standard one-time waiver.",
            f"I have applied it as {result.get('adjustment_id')} and it will clear from "
            "your balance on the next invoice.",
        ]
        return AnswerPacket("late_fee", "contained", directives,
                            facts={"fee": fee["amount"], "tenure": summary["tenure_months"]},
                            citations=ctx.citations,
                            next_steps=["Turn on autopay to avoid this",
                                        "Show me my due date"],
                            confidence=0.94)

    reason = ("a waiver has already been used in the last twelve months"
              if prior_waivers else "the account is under six months of tenure")
    return _escalate("late_fee", ctx, utterance, "Billing Care",
                     f"waiver not available automatically because {reason}")


def h_case_status(ctx: tools.ToolContext, utterance: str) -> AnswerPacket:
    cases = tools.get_case_status(ctx)
    if cases is None:
        return _needs_verification("case_status", "case status", ctx, utterance)
    if not cases:
        return AnswerPacket("case_status", "contained",
                            ["You have no open cases on the account right now."],
                            confidence=0.9)
    open_cases = [c for c in cases if c["status"] in ("open", "in_progress")] or cases[:1]
    directives = []
    for c in open_cases:
        age = (TODAY - date.fromisoformat(c["opened_at"])).days
        directives.append(
            f"{c['case_id']}, {c['subject'].lower()}, is {c['status'].replace('_', ' ')} "
            f"with {c['owner_queue']}. Opened {age} days ago, last updated "
            f"{c['last_update']}.")
        directives.append(f"Next step on it: {c['next_action'].lower()}.")
        directives.append(f"It is due to be resolved by {c['sla_due']}.")
    return AnswerPacket("case_status", "contained", directives,
                        facts={"cases": open_cases}, citations=ctx.citations,
                        next_steps=["Reschedule the visit", "Add a note to the case"],
                        confidence=0.95)


def h_outage_status(ctx: tools.ToolContext, utterance: str) -> AnswerPacket:
    status = tools.check_service_status(ctx)
    incident = (status or {}).get("incident")
    if not incident:
        return AnswerPacket("outage_status", "contained",
                            ["There is no active network incident recorded in your area."],
                            confidence=0.9)
    if incident["status"] == "active":
        directives = [
            f"Yes, there is an active incident in {incident['region']}, "
            f"{incident['cause'].lower()}, affecting about "
            f"{incident['premises_affected']} premises.",
            f"It was recorded at {incident['started_at'][11:16]} today and engineers "
            "are working on it now.",
            "If it runs past four hours you qualify for a credit, and that is applied "
            "automatically without you having to ask.",
        ]
    else:
        directives = [
            f"The most recent incident in your area, {incident['incident_id']}, was "
            f"restored on {incident['restored_at'][:10]}.",
            "Your service is not affected by a known network incident right now.",
        ]
    return AnswerPacket("outage_status", "contained", directives,
                        facts={"incident": incident}, citations=ctx.citations,
                        next_steps=["Get a text when it is fixed"], confidence=0.92)


def h_plan_guidance(ctx: tools.ToolContext, utterance: str) -> AnswerPacket:
    summary = tools.get_account_summary(ctx)
    if summary is None:
        return _needs_verification("plan_guidance", "usage and plan detail", ctx, utterance)
    usage = tools.get_usage_profile(ctx) or {}
    catalog = tools.get_plan_catalog(ctx)
    hits = tools.search_knowledge(
        ctx, "upgrade fit guidance peak utilisation seventy percent coverage mesh extender gateway",
        doc_types=["product_guide", "case_note"], include_archived=True)
    g = ctx.record_gate(policy.grounding_gate(hits, requires_policy=True))
    if g.verdict is not policy.Verdict.PASS:
        return _escalate("plan_guidance", ctx, utterance, "Tier 1", "no product guidance found")

    peak = usage.get("avg_peak_pct") or 0
    days_over = usage.get("days_over_70") or 0
    current = next((p for p in catalog if p["plan_code"] == summary["plan_code"]), None)
    gateway_age_years = (TODAY - date.fromisoformat(summary["gateway_installed"])).days / 365

    if days_over >= 3:
        nxt = next((p for p in catalog
                    if p["downstream_mbps"] > (current or {}).get("downstream_mbps", 0)
                    and p["plan_code"] != "BIZ-DED"), None)
        directives = [
            f"Your peak usage has averaged {peak}% of the {current['downstream_mbps']} Mbps "
            f"you are provisioned for, and it went over 70% on {days_over} of the last seven days.",
            "That is the threshold where more speed actually changes what you experience, "
            "so an upgrade is a reasonable move here.",
        ]
        if nxt and not (nxt["plan_code"] == "FIB-2G" and gateway_age_years > 2):
            directives.append(
                f"{nxt['plan_name']} is {_money(nxt['standard_rate'])} a month, "
                f"{_money(nxt['standard_rate'] - current['standard_rate'])} more than "
                "you pay now, and it takes effect immediately with a prorated invoice.")
        if nxt and nxt["plan_code"] == "FIB-2G" and gateway_age_years > 2:
            directives.append(
                f"I would not put you on Gigabit 2000 yet: your {summary['gateway_model']} "
                f"gateway was installed in {summary['gateway_installed'][:4]} and cannot pass "
                "more than 1 Gbps, so you would pay for speed the hardware cannot deliver.")
        directives.append("An upgrade does not extend or restart your term agreement.")
        next_steps = ["Change my plan", "What would my next bill look like"]
    else:
        directives = [
            f"Before spending anything, your peak usage averages {peak}% of the "
            f"{current['downstream_mbps']} Mbps you already have, and it did not cross "
            "70% on any of the last seven days.",
            "That points at coverage rather than capacity, and a faster plan would not "
            "change what you are seeing.",
            "The usual fix is a mesh extender at $10.00 a month, or moving the gateway "
            "out of an enclosed space, and prior cases with this pattern resolved that way.",
        ]
        next_steps = ["Add a mesh extender", "Book a technician visit"]

    return AnswerPacket("plan_guidance", "contained", directives,
                        facts={"peak": peak, "days_over_70": days_over,
                               "plan": current, "gateway": summary["gateway_model"]},
                        citations=ctx.citations, next_steps=next_steps, confidence=0.89)


def h_plan_catalog(ctx: tools.ToolContext, utterance: str) -> AnswerPacket:
    catalog = tools.get_plan_catalog(ctx)
    hits = tools.search_knowledge(ctx, "plan catalog fit guidance residential",
                                  doc_types=["product_guide"], include_archived=True)
    ctx.record_gate(policy.grounding_gate(hits, requires_policy=True))
    residential = [p for p in catalog if p["plan_code"] != "BIZ-DED"]
    directives = ["Here are the residential plans and what they suit."]
    for p in residential:
        directives.append(
            f"{p['plan_name']}, {p['downstream_mbps']} Mbps symmetric, "
            f"{_money(p['standard_rate'])} a month.")
    directives.append(
        "Which one is right depends on how much of your current speed you actually "
        "use, and I can check that on your account if you want.")
    return AnswerPacket("plan_catalog", "contained", directives,
                        facts={"catalog": residential}, citations=ctx.citations,
                        next_steps=["Check what I actually use", "Change my plan"],
                        confidence=0.9)


def h_policy_question(ctx: tools.ToolContext, utterance: str) -> AnswerPacket:
    hits = tools.search_knowledge(ctx, utterance, top_k=4, include_archived=True)
    g = ctx.record_gate(policy.grounding_gate(hits, requires_policy=True))
    if g.verdict is not policy.Verdict.PASS:
        return _escalate("policy_question", ctx, utterance, "Tier 1",
                         "question did not match an in-force policy with enough confidence")
    top = [h for h in hits if h.chunk.citable][0]
    directives = [
        f"Here is what the current policy says, from {top.chunk.doc_title}, "
        f"section \u201c{top.chunk.heading}\u201d, in force since {top.chunk.effective_date}.",
        top.chunk.brief(500),
    ]
    return AnswerPacket("policy_question", "contained", directives,
                        citations=ctx.citations,
                        next_steps=["Ask a follow-up on this policy"], confidence=0.84)


# ---------------------------------------------------------------------------
# Shared exits
# ---------------------------------------------------------------------------

def _needs_verification(intent: str, what: str, ctx: tools.ToolContext,
                        utterance: str) -> AnswerPacket:
    blocked = [g for g in ctx.gates if g.gate == "identity"
               and g.verdict is not policy.Verdict.PASS]
    reason = blocked[-1].detail if blocked else "verification required"
    if any("authorized user" in g.detail for g in blocked):
        packet = _escalate(intent, ctx, utterance, "Trust and Privacy",
                           "caller is not an authorized user on this account")
        packet.directives = [
            "I am not able to discuss this account with you.",
            "Only the account holder and users listed as authorized on the account can "
            "see account details, and possession of the account number does not change that.",
            "I am passing you to a colleague who can talk through how to be added.",
        ]
        return packet
    return AnswerPacket(
        intent=intent, disposition="contained",
        directives=[
            f"I can help with that, but I need to verify you first before I can share {what}.",
            "Can you confirm the service ZIP code on the account and the last four digits "
            "of the card on file?",
        ],
        next_steps=["Verify me"], confidence=0.8)


def _escalate(intent: str, ctx: tools.ToolContext, utterance: str,
              queue: str, reason: str) -> AnswerPacket:
    summary = f"Customer contacted about {intent.replace('_', ' ')}. Agent stopped because {reason}."
    packet_data = tools.handoff_to_human(ctx, queue, reason, summary, utterance)
    return AnswerPacket(
        intent=intent, disposition="escalated",
        directives=[
            f"This one needs a person, so I am handing you to {queue} now.",
            "I have passed across what you told me, what I checked and the policies "
            "involved, so you will not have to start over.",
        ],
        citations=ctx.citations,
        next_steps=[f"Continue with {queue}"],
        handoff=packet_data, confidence=0.99)


HANDLERS: dict[str, Callable[[tools.ToolContext, str], AnswerPacket]] = {
    "bill_explain": h_bill_explain,
    "outage_credit": h_outage_credit,
    "late_fee": h_late_fee,
    "case_status": h_case_status,
    "outage_status": h_outage_status,
    "plan_guidance": h_plan_guidance,
    "plan_catalog": h_plan_catalog,
    "policy_question": h_policy_question,
}


# ---------------------------------------------------------------------------
# Composition
# ---------------------------------------------------------------------------

COMPOSER_SYSTEM = """You write the customer-facing reply for a broadband \
provider's servicing agent.

You will be given a JSON packet of statements that have already been verified \
against the customer's records and the company's in-force policy documents.

Rules, without exception:
- Use only the facts in the packet. Do not add numbers, dates, policy claims, \
promises, apologies for things not in the packet, or offers of any kind.
- Every figure you write must appear verbatim in the packet.
- Keep it to short plain sentences a person can act on. No bullet lists, no \
greeting, no sign-off, no "I'd be happy to".
- Say the most useful thing first.

Return only the reply text."""


class TemplateComposer:
    """Deterministic. This is what runs when there is no API key, and it is
    what the eval suite scores, because a template cannot drift between runs."""

    name = "template"

    def compose(self, packet: AnswerPacket) -> str:
        return " ".join(d.strip() for d in packet.directives if d)


class ClaudeComposer:
    """Language layer. Facts stay in the packet; only the wording is generated."""

    name = "claude"

    def __init__(self, model: str = "claude-sonnet-4-6") -> None:
        from anthropic import Anthropic  # imported lazily so the demo runs without it
        self.client = Anthropic()
        self.model = model

    def compose(self, packet: AnswerPacket) -> str:
        import json
        response = self.client.messages.create(
            model=self.model, max_tokens=600, system=COMPOSER_SYSTEM,
            messages=[{"role": "user", "content": json.dumps(
                {"intent": packet.intent, "disposition": packet.disposition,
                 "statements": packet.directives}, indent=2)}],
        )
        return "".join(b.text for b in response.content if b.type == "text").strip()


NUMBER = re.compile(r"\$?\d[\d,]*\.?\d*%?")


def grounding_validator(reply: str, packet: AnswerPacket) -> tuple[bool, list[str]]:
    """Every number in the generated reply must exist in the approved packet.

    This is the cheapest useful hallucination check in a servicing context,
    because in servicing the harm is almost always a number: a credit amount,
    a date, a fee, a speed. A failed check does not get shown to the customer;
    it falls back to the template and is logged as a composer defect.
    """
    source = " ".join(packet.directives)
    approved = {n.strip("$,%") for n in NUMBER.findall(source)}
    offenders = [n for n in NUMBER.findall(reply) if n.strip("$,%") not in approved]
    return (not offenders), offenders


def get_composer():
    if os.getenv("ANTHROPIC_API_KEY") and os.getenv("COMPOSER", "template") == "claude":
        try:
            return ClaudeComposer()
        except Exception:
            return TemplateComposer()
    return TemplateComposer()


# ---------------------------------------------------------------------------
# Turn execution
# ---------------------------------------------------------------------------

@dataclass
class Turn:
    session_id: str
    turn_id: str
    utterance: str
    reply: str
    intent: str
    disposition: str
    confidence: float
    verification: str
    trace: list[dict]
    gates: list[dict]
    citations: list[dict]
    next_steps: list[str]
    handoff: dict | None
    composer: str
    composer_fallback: bool
    latency_ms: float


class ServicingAgent:
    def __init__(self, wh: warehouse.SqliteWarehouse | None = None,
                 ix: retrieval.KnowledgeIndex | None = None) -> None:
        self.wh = wh or warehouse.bootstrap()
        self.ix = ix or retrieval.index()
        self.composer = get_composer()

    def handle(self, session_id: str, utterance: str, verification: str,
               customer: dict | None, is_authorized_user: bool = True) -> Turn:
        t0 = time.perf_counter()
        ctx = tools.ToolContext(wh=self.wh, ix=self.ix,
                                verification=verification, customer=customer)
        if not is_authorized_user:
            ctx.verification = "L0"
            ctx.record_gate(policy.GateResult(
                "identity", policy.Verdict.BLOCK, "POL-IDV-005 §3",
                "caller is not listed as an authorized user; treated as L0"))

        scope = ctx.record_gate(policy.scope_gate(utterance))
        if scope.verdict is policy.Verdict.ESCALATE:
            queue = scope.detail.split("route to ")[-1]
            packet = _escalate("out_of_scope", ctx, utterance, queue, scope.detail)
            intent, confidence = "out_of_scope", 0.97
        else:
            intent, confidence = route_intent(utterance)
            ctx.trace.append(tools.TraceStep(
                "resolve", f"intent — {intent}",
                {"confidence": confidence, "portfolio_size": len(HANDLERS)}))
            handler = HANDLERS.get(intent)
            if handler is None:
                packet = _escalate("unclassified", ctx, utterance, "Tier 1",
                                   "intent is outside the MVP portfolio of eight")
            else:
                packet = handler(ctx, utterance)

        reply = self.composer.compose(packet)
        ok, offenders = grounding_validator(reply, packet)
        fallback = False
        if not ok:
            reply = TemplateComposer().compose(packet)
            fallback = True
            ctx.trace.append(tools.TraceStep(
                "gate", "grounding validator — block",
                {"gate": "composer_validator", "verdict": "block",
                 "rule": "no unapproved figures",
                 "detail": f"generated reply introduced {offenders}; reverted to "
                           "the approved wording"}))
        else:
            ctx.trace.append(tools.TraceStep(
                "gate", "grounding validator — pass",
                {"gate": "composer_validator", "verdict": "pass",
                 "rule": "no unapproved figures",
                 "detail": "every figure in the reply is present in the approved packet"}))

        return Turn(
            session_id=session_id, turn_id=f"T-{uuid.uuid4().hex[:8]}",
            utterance=utterance, reply=reply, intent=packet.intent,
            disposition=packet.disposition, confidence=packet.confidence or confidence,
            verification=ctx.verification,
            trace=[s.as_dict() for s in ctx.trace],
            gates=[g.as_dict() for g in ctx.gates],
            citations=packet.citations, next_steps=packet.next_steps,
            handoff=packet.handoff, composer=self.composer.name,
            composer_fallback=fallback,
            latency_ms=round((time.perf_counter() - t0) * 1000, 1),
        )
