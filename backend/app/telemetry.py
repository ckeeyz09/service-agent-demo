"""Measurement.

Instrumentation is not an afterthought bolted on for a dashboard. Every KPI
the sponsor is asked to commit to has a field in the turn record that moves
it, and the metric is emitted by the same code path that produces the answer.
If a metric cannot be computed from the turn record, the agent is not
designed to move it, and it should not be on the commitment list.

The guardrail metrics matter more than the headline ones. Containment is
trivially gameable: an agent that answers confidently and wrongly contains
beautifully and shows up as a repeat contact and a complaint two days later.
So repeat-contact rate, false-containment and credit leakage are tracked
alongside, and the recommendation to the sponsor is that a containment target
is only accepted with a paired guardrail floor.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from statistics import mean
from typing import Any

# Illustrative baseline for the demo. In a real engagement these four numbers
# come out of the first discovery session, and refusing to start until they
# exist is most of the value an FDE adds in week one.
DEFAULT_ASSUMPTIONS = {
    "monthly_contacts": 420_000,
    "in_scope_share": 0.46,          # share of contact reasons in the MVP portfolio
    "human_cost_per_contact": 6.80,  # fully loaded
    "agent_cost_per_contact": 0.31,  # inference + retrieval + platform
    "human_aht_minutes": 9.2,
    "handoff_aht_saving_minutes": 2.4,  # warm transfer arrives with context
    "human_cost_per_minute": 0.74,
    "repeat_contact_rate_baseline": 0.19,
}


@dataclass
class TurnRecord:
    session_id: str
    turn_id: str
    intent: str
    disposition: str
    confidence: float
    verification: str
    latency_ms: float
    citation_count: int
    gate_blocks: int
    credit_issued: float
    credit_held: float
    composer_fallback: bool
    had_handoff: bool
    at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))


class Telemetry:
    def __init__(self) -> None:
        self.turns: list[TurnRecord] = []
        self.assumptions = dict(DEFAULT_ASSUMPTIONS)

    # -- capture ------------------------------------------------------------
    def record(self, turn) -> TurnRecord:
        issued = held = 0.0
        for step in turn.trace:
            if step["kind"] != "action":
                continue
            label = step["label"]
            if label.startswith("service credit issued"):
                issued += float(label.split("$")[-1])
            elif "held for approval" in label:
                held += float(label.split("$")[1].split(" ")[0])
        rec = TurnRecord(
            session_id=turn.session_id, turn_id=turn.turn_id, intent=turn.intent,
            disposition=turn.disposition, confidence=turn.confidence,
            verification=turn.verification, latency_ms=turn.latency_ms,
            citation_count=len(turn.citations),
            gate_blocks=sum(1 for g in turn.gates if g["verdict"] != "pass"),
            credit_issued=issued, credit_held=held,
            composer_fallback=turn.composer_fallback,
            had_handoff=turn.handoff is not None,
        )
        self.turns.append(rec)
        return rec

    def reset(self) -> None:
        self.turns.clear()

    # -- aggregate ----------------------------------------------------------
    def kpis(self) -> dict[str, Any]:
        n = len(self.turns)
        if n == 0:
            return {"turns": 0, "sessions": 0, "empty": True,
                    "assumptions": self.assumptions,
                    "value": self._value(0, 0)}

        by_session: dict[str, list[TurnRecord]] = defaultdict(list)
        for t in self.turns:
            by_session[t.session_id].append(t)
        outcomes = [s[-1].disposition for s in by_session.values()]
        sessions = len(by_session)
        contained = sum(1 for o in outcomes if o == "contained")
        escalated = sum(1 for o in outcomes if o == "escalated")
        approval = sum(1 for o in outcomes if o == "approval_required")

        answered = [t for t in self.turns if t.disposition == "contained"]
        grounded = [t for t in answered if t.citation_count > 0]
        handoffs = [t for t in self.turns if t.disposition == "escalated"]

        return {
            "empty": False,
            "turns": n,
            "sessions": sessions,
            "containment_rate": round(contained / sessions, 3),
            # Session-level containment is the right contact-centre convention,
            # but a demo session deliberately mixes several intents, so the
            # per-turn rate is also reported rather than letting one escalation
            # at the end of a session read as a failed contact.
            "turn_containment_rate": round(
                sum(1 for t in self.turns if t.disposition == "contained") / n, 3),
            "escalation_rate": round(escalated / sessions, 3),
            "approval_rate": round(approval / sessions, 3),
            "grounded_answer_rate": round(len(grounded) / len(answered), 3) if answered else None,
            "briefed_handoff_rate": round(
                sum(1 for t in handoffs if t.had_handoff) / len(handoffs), 3) if handoffs else None,
            "avg_latency_ms": round(mean(t.latency_ms for t in self.turns), 1),
            "p90_latency_ms": round(sorted(t.latency_ms for t in self.turns)[
                min(int(0.9 * n), n - 1)], 1),
            "avg_turns_per_session": round(n / sessions, 2),
            "policy_gate_blocks": sum(t.gate_blocks for t in self.turns),
            "composer_defects_caught": sum(1 for t in self.turns if t.composer_fallback),
            "credit_issued_total": round(sum(t.credit_issued for t in self.turns), 2),
            "credit_held_for_approval": round(sum(t.credit_held for t in self.turns), 2),
            "intent_mix": dict(Counter(t.intent for t in self.turns).most_common()),
            "disposition_mix": dict(Counter(outcomes).most_common()),
            "assumptions": self.assumptions,
            # The value model runs off turn-level rates: a demo session mixes
            # intents deliberately, and one escalation at the end should not
            # zero out the deflection value of everything before it.
            "value": self._value(
                sum(1 for t in self.turns if t.disposition == "contained") / n,
                sum(1 for t in self.turns if t.disposition == "escalated") / n),
        }

    def _value(self, containment: float, escalation: float) -> dict[str, Any]:
        a = self.assumptions
        in_scope = a["monthly_contacts"] * a["in_scope_share"]
        deflected = in_scope * containment
        unit_saving = a["human_cost_per_contact"] - a["agent_cost_per_contact"]
        deflection_value = deflected * unit_saving
        handoff_value = (in_scope * escalation
                         * a["handoff_aht_saving_minutes"] * a["human_cost_per_minute"])
        agent_cost = in_scope * a["agent_cost_per_contact"]
        return {
            "in_scope_contacts_monthly": int(in_scope),
            "contained_monthly": int(deflected),
            "deflection_value_monthly": round(deflection_value, 0),
            "handoff_efficiency_value_monthly": round(handoff_value, 0),
            "agent_run_cost_monthly": round(agent_cost, 0),
            "net_monthly": round(deflection_value + handoff_value - agent_cost, 0),
            "net_annualised": round((deflection_value + handoff_value - agent_cost) * 12, 0),
            "note": "Modelled from observed containment in this session against the "
                    "sponsor's baseline. Every input is editable; the point of the model "
                    "is to make the sponsor argue with the assumptions, not the output.",
        }


# ---------------------------------------------------------------------------
# The commitment set put to the sponsor
# ---------------------------------------------------------------------------

KPI_TREE = {
    "north_star": {
        "name": "Cost per resolved contact",
        "baseline": "$6.80",
        "target": "$4.05 by end of quarter two",
        "why": "It is the only measure that cannot be gamed by moving work "
               "sideways. Deflection that creates a repeat contact does not move it.",
    },
    "commit": [
        {"kpi": "Containment rate, in-scope intents", "baseline": "0%",
         "target": "55% at 90 days, 70% at 180",
         "design_link": "Eight-intent portfolio chosen by contact-reason volume; "
                        "each intent has a deterministic plan and a tested exit.",
         "instrument": "disposition on the final turn of a session"},
        {"kpi": "Repeat contact within 7 days", "baseline": "19%",
         "target": "no worse than 19%, floor enforced",
         "design_link": "Guardrail. Grounding gate and authority-ranked retrieval exist "
                        "to stop confident wrong answers, which is what drives repeats.",
         "instrument": "join agent sessions to subsequent contacts on customer_id"},
        {"kpi": "First-contact resolution", "baseline": "71%",
         "target": "78%",
         "design_link": "Warehouse reads happen before the reply, so the agent answers "
                        "with the account in front of it rather than asking for it.",
         "instrument": "contained sessions with no follow-up contact in 72 hours"},
        {"kpi": "Handle time on escalated contacts", "baseline": "9.2 min",
         "target": "6.8 min",
         "design_link": "Every handoff carries a structured briefing packet: verbatim, "
                        "facts already pulled, policies consulted, verification level.",
         "instrument": "AHT on cases with an attached handoff_id vs without"},
        {"kpi": "Grounded answer rate", "baseline": "n/a",
         "target": "100% of policy claims cite an in-force document",
         "design_link": "Grounding gate refuses rather than answers when retrieval is "
                        "weak or only transcript-level evidence exists.",
         "instrument": "citation count on contained turns making a policy claim"},
        {"kpi": "Credit leakage per 1,000 contacts", "baseline": "$412",
         "target": "no worse than baseline",
         "design_link": "Guardrail. Authority matrix in code: $25 automated, $100 "
                        "supervisor, retention never. Formula credits computed, not judged.",
         "instrument": "sum of adjustments written by issued_by = servicing_agent"},
        {"kpi": "CSAT on contained contacts", "baseline": "4.1 / 5",
         "target": "no worse than 4.1",
         "design_link": "Guardrail. Scope gate routes cancellation, disputes and "
                        "vulnerability signals to people on the first turn.",
         "instrument": "post-contact survey, segmented by disposition"},
    ],
    "refuse_to_commit": [
        {"kpi": "Headcount reduction",
         "why": "Wrong instrument at MVP. Commit to cost per resolved contact and let "
                "the workforce plan follow the evidence in quarter three, once the "
                "guardrail metrics have held for a full quarter."},
        {"kpi": "Blanket deflection percentage across all contacts",
         "why": "Invites the agent to contain contacts it should route. Scope the "
                "denominator to the intent portfolio or the number lies."},
    ],
}

INTENT_PORTFOLIO = [
    {"intent": "Bill explanation, proration and roll-off", "volume_share": 0.14,
     "automation": "in", "value": 5, "feasibility": 5,
     "rationale": "Highest volume, fully answerable from invoice lines plus one policy "
                  "section, zero write authority needed."},
    {"intent": "Case and appointment status", "volume_share": 0.11,
     "automation": "in", "value": 4, "feasibility": 5,
     "rationale": "Pure read. L1 verification. The 'where is my technician' contact."},
    {"intent": "Outage status", "volume_share": 0.07,
     "automation": "in", "value": 4, "feasibility": 5,
     "rationale": "Read against the incident register, spikes exactly when the contact "
                  "centre is least able to absorb it."},
    {"intent": "Outage credit", "volume_share": 0.05,
     "automation": "in", "value": 5, "feasibility": 4,
     "rationale": "Formula-derived, so the amount is computed and auditable rather than "
                  "negotiated. Cap and duplicate-credit check in code."},
    {"intent": "Late fee waiver", "volume_share": 0.04,
     "automation": "in", "value": 4, "feasibility": 5,
     "rationale": "Clean eligibility rule and a small bounded write. Good first proof "
                  "that the agent can act, not just talk."},
    {"intent": "Product and plan guidance", "volume_share": 0.06,
     "automation": "in", "value": 5, "feasibility": 3,
     "rationale": "Only in scope because usage data makes it evidence-based. Recommending "
                  "an upgrade the data does not support buys a repeat contact."},
    {"intent": "General policy questions", "volume_share": 0.05,
     "automation": "in", "value": 3, "feasibility": 5,
     "rationale": "No verification needed, pure retrieval, safe place to prove the "
                  "grounding gate in production."},
    {"intent": "Identity and access", "volume_share": 0.03,
     "automation": "in", "value": 3, "feasibility": 4,
     "rationale": "Not a customer intent so much as a precondition for the other seven."},
    {"intent": "Cancellation and retention", "volume_share": 0.09,
     "automation": "out", "value": 5, "feasibility": 1,
     "rationale": "Deliberately out. Highest financial stakes per contact and the one "
                  "place a wrong automated answer is unrecoverable. Route on first signal."},
    {"intent": "Billing disputes and fraud", "volume_share": 0.04,
     "automation": "out", "value": 3, "feasibility": 1,
     "rationale": "Regulated process with evidentiary requirements. Out at any maturity."},
    {"intent": "Technical troubleshooting, live", "volume_share": 0.16,
     "automation": "later", "value": 5, "feasibility": 2,
     "rationale": "Biggest prize and the biggest build. Needs device telemetry and a "
                  "remote-action tool surface. Phase two, once the gate layer is trusted."},
    {"intent": "Moves, transfers and provisioning", "volume_share": 0.08,
     "automation": "later", "value": 4, "feasibility": 2,
     "rationale": "Depends on order-management write access that does not exist yet."},
    {"intent": "Everything else", "volume_share": 0.08,
     "automation": "out", "value": 2, "feasibility": 1,
     "rationale": "The long tail. Routed, measured, and revisited at 90 days with real "
                  "data instead of guesses."},
]
