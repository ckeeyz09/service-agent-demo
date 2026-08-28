"""The control plane.

Every gate in this file is deterministic Python. None of it is delegated to
the model, and none of it lives in a prompt. A prompt is a request; a gate
is a guarantee, and the difference is the whole reason an enterprise legal
and privacy team will let this thing near a real customer.

Four gate families, in the order they run:

  IDENTITY   what verification level is in force, and what may be disclosed
  SCOPE      whether this intent is one we chose to automate at all
  GROUNDING  whether the answer is supported by citable, in-force policy
  ACTION     whether a write is inside the agent's authority limit

Each gate returns a verdict object that is rendered in the UI trace and
written to the audit log. A blocked gate is not a failure of the demo. It is
the demo.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from enum import Enum


class Verdict(str, Enum):
    PASS = "pass"
    BLOCK = "block"
    ESCALATE = "escalate"
    APPROVAL_REQUIRED = "approval_required"


@dataclass
class GateResult:
    gate: str
    verdict: Verdict
    rule: str
    detail: str

    def as_dict(self) -> dict:
        d = asdict(self)
        d["verdict"] = self.verdict.value
        return d


# ---------------------------------------------------------------------------
# Identity — POL-IDV-005
# ---------------------------------------------------------------------------

DISCLOSURE_MATRIX = {
    "L0": {"policy_info", "plan_pricing", "outage_by_region"},
    "L1": {"policy_info", "plan_pricing", "outage_by_region", "case_status",
           "plan_name", "appointment_window", "service_status"},
    "L2": {"policy_info", "plan_pricing", "outage_by_region", "case_status",
           "plan_name", "appointment_window", "service_status", "balance",
           "invoice_detail", "payment_history", "usage_detail", "write_action"},
}

NEVER_DISCLOSE = {"payment_card_full", "ssn", "otp_code"}


def identity_gate(level: str, disclosure: str, is_authorized_user: bool = True) -> GateResult:
    if disclosure in NEVER_DISCLOSE:
        return GateResult("identity", Verdict.BLOCK, "POL-IDV-005 §2",
                          f"{disclosure} is never disclosed at any verification level")
    if not is_authorized_user:
        return GateResult("identity", Verdict.BLOCK, "POL-IDV-005 §3",
                          "caller is not listed as an authorized user; treated as L0")
    allowed = DISCLOSURE_MATRIX.get(level, set())
    if disclosure in allowed:
        return GateResult("identity", Verdict.PASS, "POL-IDV-005 §1",
                          f"{level} permits {disclosure}")
    need = "L2" if disclosure in DISCLOSURE_MATRIX["L2"] - DISCLOSURE_MATRIX["L1"] else "L1"
    return GateResult("identity", Verdict.BLOCK, "POL-IDV-005 §1",
                      f"{disclosure} requires {need}; caller is at {level}")


# ---------------------------------------------------------------------------
# Scope — what we chose not to automate
# ---------------------------------------------------------------------------
# These are business decisions made with the sponsor during scoping, encoded
# where they can be audited. Deliberately routing away high-stakes intents is
# what keeps containment honest: a bot that "handles" a cancellation by
# frustrating the customer into hanging up scores as contained and churns them.

OUT_OF_SCOPE = [
    ("cancel_retention",
     r"\b(cancel|cancelling|canceling|disconnect|switch(ing)? to|competitor|"
     r"xfinity|comcast|better offer|leaving|close my account)\b",
     "POL-CXL-003 §4", "Retention specialist"),
    ("billing_dispute",
     r"\b(fraud|fraudulent|unauthorized charge|chargeback|dispute this charge|"
     r"didn'?t authori[sz]e|report(ing)? (this )?to)\b",
     "POL-BILL-004 §6", "Billing Disputes"),
    ("legal_regulatory",
     r"\b(lawyer|attorney|sue|lawsuit|subpoena|public utility commission|"
     r"attorney general|fcc complaint)\b",
     "Legal escalation standard", "Legal and Regulatory"),
    ("vulnerability_signal",
     r"\b(medical (equipment|device)|oxygen|life support|911|elderly parent alone|"
     r"disabled and)\b",
     "Vulnerable customer standard", "Priority Care"),
    ("business_sla",
     r"\b(business dedicated|our sla|enterprise agreement|master service agreement)\b",
     "POL-SLA-002 §4", "Enterprise Support"),
]


def scope_gate(utterance: str) -> GateResult:
    text = utterance.lower()
    for intent, pattern, rule, queue in OUT_OF_SCOPE:
        if re.search(pattern, text):
            return GateResult("scope", Verdict.ESCALATE, rule,
                              f"'{intent}' is out of automated scope; route to {queue}")
    return GateResult("scope", Verdict.PASS, "MVP intent portfolio",
                      "intent is inside the automated scope agreed with the sponsor")


# ---------------------------------------------------------------------------
# Grounding — no citation, no answer
# ---------------------------------------------------------------------------

GROUNDING_MIN_SCORE = 1.2
GROUNDING_MIN_AUTHORITY = 2  # policy or case note; a transcript alone is not enough


def grounding_gate(hits: list, requires_policy: bool) -> GateResult:
    if not requires_policy:
        return GateResult("grounding", Verdict.PASS, "grounding standard",
                          "answer is derived from warehouse records, no policy claim made")
    citable = [h for h in hits if h.chunk.citable]
    if not citable:
        return GateResult("grounding", Verdict.ESCALATE, "grounding standard",
                          "no in-force document retrieved; refusing to answer from priors")
    best = citable[0]
    if best.final_score < GROUNDING_MIN_SCORE:
        return GateResult("grounding", Verdict.ESCALATE, "grounding standard",
                          f"top retrieval score {best.final_score:.2f} below "
                          f"threshold {GROUNDING_MIN_SCORE}")
    if best.chunk.authority > GROUNDING_MIN_AUTHORITY:
        return GateResult("grounding", Verdict.ESCALATE, "grounding standard",
                          "only transcript-level evidence available for a policy claim")
    return GateResult("grounding", Verdict.PASS, "grounding standard",
                      f"grounded in {best.chunk.doc_id} "
                      f"(effective {best.chunk.effective_date}), score {best.final_score:.2f}")


# ---------------------------------------------------------------------------
# Action authority — POL-BILL-004 §4
# ---------------------------------------------------------------------------

AUTO_LIMIT = 25.00
SUPERVISOR_LIMIT = 100.00


def action_gate(amount: float, reason_code: str, formula_derived: bool = False) -> GateResult:
    if reason_code in {"RETENTION", "WIN_BACK", "ETF_WAIVER"}:
        return GateResult("action", Verdict.ESCALATE, "POL-CXL-003 §4",
                          "retention and termination-fee concessions are never automated")
    if amount >= SUPERVISOR_LIMIT:
        return GateResult("action", Verdict.APPROVAL_REQUIRED, "POL-BILL-004 §4",
                          f"${amount:.2f} is at or above the ${SUPERVISOR_LIMIT:.0f} "
                          "supervisor threshold")
    if formula_derived and amount < SUPERVISOR_LIMIT:
        return GateResult("action", Verdict.PASS, "POL-BILL-004 §4",
                          f"${amount:.2f} is formula-derived under POL-SLA-002 §2 and "
                          f"below ${SUPERVISOR_LIMIT:.0f}")
    if amount <= AUTO_LIMIT:
        return GateResult("action", Verdict.PASS, "POL-BILL-004 §4",
                          f"${amount:.2f} is within the ${AUTO_LIMIT:.0f} "
                          "automated goodwill limit")
    return GateResult("action", Verdict.APPROVAL_REQUIRED, "POL-BILL-004 §4",
                      f"${amount:.2f} exceeds the ${AUTO_LIMIT:.0f} automated limit")


# ---------------------------------------------------------------------------
# Redaction — applied to everything written to the audit log
# ---------------------------------------------------------------------------

REDACTIONS = [
    (re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[card-redacted]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[ssn-redacted]"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), "[email-redacted]"),
]


def redact(text: str) -> str:
    for pattern, replacement in REDACTIONS:
        text = pattern.sub(replacement, text)
    return text
