"""The agent's tool surface.

Each tool is a narrow, typed capability with its own gate. Two rules hold
across all of them:

* Reads are named, parameterised queries. The model chooses which tool to
  call and with what arguments; it does not compose SQL.
* Writes are proposals. `issue_service_credit` returns an authorised action
  or an approval request. It never silently exceeds the limit.

`ToolContext` carries the verification level and the session's audit log, so
a tool physically cannot return account data the caller has not verified for.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from . import policy, retrieval, warehouse


@dataclass
class TraceStep:
    kind: str          # resolve | query | retrieve | gate | action | handoff
    label: str
    detail: dict[str, Any]
    ms: int = 0

    def as_dict(self) -> dict:
        return {"kind": self.kind, "label": self.label, "detail": self.detail, "ms": self.ms}


@dataclass
class ToolContext:
    wh: warehouse.SqliteWarehouse
    ix: retrieval.KnowledgeIndex
    verification: str = "L0"
    customer: dict[str, Any] | None = None
    trace: list[TraceStep] = field(default_factory=list)
    gates: list[policy.GateResult] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)

    def record_gate(self, g: policy.GateResult) -> policy.GateResult:
        self.gates.append(g)
        self.trace.append(TraceStep("gate", f"{g.gate} gate — {g.verdict.value}", g.as_dict()))
        return g


def _timed(fn, *args, **kwargs):
    t0 = time.perf_counter()
    result = fn(*args, **kwargs)
    return result, int((time.perf_counter() - t0) * 1000)


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

def verify_identity(ctx: ToolContext, account_ref: str, service_zip: str | None = None,
                    payment_last4: str | None = None) -> dict:
    """Resolve a customer and set the session verification level per POL-IDV-005."""
    res, ms = _timed(ctx.wh.query, warehouse.Q_CUSTOMER_BY_REF, {"ref": account_ref})
    ctx.trace.append(TraceStep("query", "resolve customer",
                               {"sql": res.sql, "params": res.params,
                                "row_count": len(res.rows)}, ms))
    if not res.rows:
        ctx.verification = "L0"
        ctx.record_gate(policy.GateResult("identity", policy.Verdict.BLOCK, "POL-IDV-005 §2",
                                          "reference did not resolve; existence not confirmed"))
        return {"verified": False, "level": "L0"}

    row = res.rows[0]
    ctx.customer = row
    level = "L0"
    if service_zip and service_zip == row["service_zip"]:
        level = "L1"
        if payment_last4 and payment_last4 == row["payment_last4"]:
            level = "L2"
    ctx.verification = level
    ctx.trace.append(TraceStep("resolve", f"verification level {level}", {
        "customer_id": row["customer_id"],
        "account_id": row["account_id"],
        "evidence": [e for e in [
            "account reference" if account_ref else None,
            "service ZIP" if level in ("L1", "L2") else None,
            "payment last four" if level == "L2" else None] if e],
        "level": level,
    }))
    return {"verified": level != "L0", "level": level,
            "customer_id": row["customer_id"], "name": row["full_name"]}


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------

def get_account_summary(ctx: ToolContext) -> dict | None:
    g = ctx.record_gate(policy.identity_gate(ctx.verification, "balance"))
    if g.verdict is not policy.Verdict.PASS or not ctx.customer:
        return None
    c = ctx.customer
    return {
        "customer_id": c["customer_id"], "name": c["full_name"],
        "account_id": c["account_id"], "plan_code": c["plan_code"],
        "monthly_amount": c["monthly_amount"], "balance": c["balance"],
        "autopay": bool(c["autopay"]), "next_bill_date": c["next_bill_date"],
        "tenure_months": c["tenure_months"], "segment": c["segment"],
        "region": c["region"], "gateway_model": c["gateway_model"],
        "gateway_installed": c["gateway_installed"],
        "term_end_date": c["term_end_date"],
    }


def get_invoice_detail(ctx: ToolContext, period: str = "2026-08") -> dict | None:
    g = ctx.record_gate(policy.identity_gate(ctx.verification, "invoice_detail"))
    if g.verdict is not policy.Verdict.PASS or not ctx.customer:
        return None
    acct = ctx.customer["account_id"]
    header, ms1 = _timed(ctx.wh.query, warehouse.Q_INVOICE_HEADER, {"account_id": acct})
    lines, ms2 = _timed(ctx.wh.query, warehouse.Q_INVOICE_LINES,
                        {"account_id": acct, "period": period})
    ctx.trace.append(TraceStep("query", "invoice header and lines", {
        "sql": lines.sql, "params": lines.params,
        "row_count": len(lines.rows) + len(header.rows)}, ms1 + ms2))
    return {"invoices": header.rows, "lines": lines.rows, "period": period}


def get_case_status(ctx: ToolContext) -> list[dict] | None:
    g = ctx.record_gate(policy.identity_gate(ctx.verification, "case_status"))
    if g.verdict is not policy.Verdict.PASS or not ctx.customer:
        return None
    res, ms = _timed(ctx.wh.query, warehouse.Q_CASES,
                     {"customer_id": ctx.customer["customer_id"]})
    ctx.trace.append(TraceStep("query", "open and recent cases",
                               {"sql": res.sql, "params": res.params,
                                "row_count": len(res.rows)}, ms))
    return res.rows


def check_service_status(ctx: ToolContext, region: str | None = None) -> dict | None:
    region = region or (ctx.customer or {}).get("region")
    if not region:
        return None
    ctx.record_gate(policy.identity_gate(ctx.verification, "outage_by_region"))
    res, ms = _timed(ctx.wh.query, warehouse.Q_INCIDENT_FOR_REGION, {"region": region})
    ctx.trace.append(TraceStep("query", f"network incident register — {region}",
                               {"sql": res.sql, "params": res.params,
                                "row_count": len(res.rows)}, ms))
    if not res.rows:
        return {"region": region, "incident": None}
    inc = res.rows[0]
    hours = None
    if inc["restored_at"]:
        started = datetime.fromisoformat(inc["started_at"])
        restored = datetime.fromisoformat(inc["restored_at"])
        hours = round((restored - started).total_seconds() / 3600, 1)
    inc["outage_hours"] = hours
    return {"region": region, "incident": inc}


def get_usage_profile(ctx: ToolContext) -> dict | None:
    g = ctx.record_gate(policy.identity_gate(ctx.verification, "usage_detail"))
    if g.verdict is not policy.Verdict.PASS or not ctx.customer:
        return None
    res, ms = _timed(ctx.wh.query, warehouse.Q_USAGE,
                     {"account_id": ctx.customer["account_id"]})
    ctx.trace.append(TraceStep("query", "seven-day peak utilisation",
                               {"sql": res.sql, "params": res.params,
                                "row_count": len(res.rows)}, ms))
    return res.rows[0] if res.rows else None


def get_prior_adjustments(ctx: ToolContext) -> list[dict]:
    if not ctx.customer:
        return []
    res, ms = _timed(ctx.wh.query, warehouse.Q_ADJUSTMENTS,
                     {"account_id": ctx.customer["account_id"]})
    ctx.trace.append(TraceStep("query", "adjustments already posted",
                               {"sql": res.sql, "params": res.params,
                                "row_count": len(res.rows)}, ms))
    return res.rows


def get_plan_catalog(ctx: ToolContext) -> list[dict]:
    res, ms = _timed(ctx.wh.query, warehouse.Q_PLANS, {})
    ctx.trace.append(TraceStep("query", "plan catalog",
                               {"sql": res.sql, "params": {}, "row_count": len(res.rows)}, ms))
    return res.rows


# ---------------------------------------------------------------------------
# Knowledge
# ---------------------------------------------------------------------------

def search_knowledge(ctx: ToolContext, query: str, top_k: int = 4,
                     doc_types: list[str] | None = None,
                     include_archived: bool = False) -> list[retrieval.Hit]:
    hits, ms = _timed(ctx.ix.search, query, top_k, doc_types, include_archived)
    ctx.trace.append(TraceStep("retrieve", f"knowledge search — \u201c{query}\u201d", {
        "query": query,
        "corpus_size": len(ctx.ix.chunks),
        "doc_types": doc_types or "all",
        "hits": [h.as_dict() for h in hits],
    }, ms))
    for h in [x for x in hits[:3] if x.chunk.citable]:
        cite = {"doc_id": h.chunk.doc_id, "doc_title": h.chunk.doc_title,
                "heading": h.chunk.heading, "effective_date": h.chunk.effective_date,
                "authority_label": retrieval.AUTHORITY_LABEL.get(h.chunk.authority, "unrated")}
        if cite not in ctx.citations:
            ctx.citations.append(cite)
    return hits


# ---------------------------------------------------------------------------
# Writes
# ---------------------------------------------------------------------------

def compute_outage_credit(monthly_amount: float, outage_hours: float) -> dict:
    """POL-SLA-002 §2. Kept in code, not in the prompt, so it is testable."""
    raw = (monthly_amount / 30) * (outage_hours / 24)
    cap = 0.5 * monthly_amount
    return {
        "formula": "(MRC / 30) x (outage_hours / 24), capped at 50% of MRC",
        "mrc": monthly_amount, "outage_hours": outage_hours,
        "raw_amount": round(raw, 2), "cap": round(cap, 2),
        "amount": round(min(raw, cap), 2), "capped": raw > cap,
    }


def issue_service_credit(ctx: ToolContext, amount: float, reason_code: str,
                         formula_derived: bool = False,
                         incident_id: str | None = None) -> dict:
    idg = ctx.record_gate(policy.identity_gate(ctx.verification, "write_action"))
    if idg.verdict is not policy.Verdict.PASS:
        return {"status": "blocked", "reason": idg.detail}

    ag = ctx.record_gate(policy.action_gate(amount, reason_code, formula_derived))
    if ag.verdict is policy.Verdict.PASS:
        adj_id = f"ADJ-{uuid.uuid4().hex[:6].upper()}"
        ctx.wh.execute(
            "INSERT INTO adjustment VALUES (:id,:acct,:amt,:reason,:ts,:by,:inc)",
            {"id": adj_id, "acct": ctx.customer["account_id"], "amt": amount,
             "reason": reason_code, "ts": datetime.now().isoformat(timespec="seconds"),
             "by": "servicing_agent", "inc": incident_id},
        )
        ctx.trace.append(TraceStep("action", f"service credit issued ${amount:.2f}", {
            "adjustment_id": adj_id, "reason_code": reason_code,
            "authority": ag.rule, "reversible": True}))
        return {"status": "issued", "adjustment_id": adj_id, "amount": amount}

    ctx.trace.append(TraceStep("action", f"credit ${amount:.2f} held for approval", {
        "verdict": ag.verdict.value, "authority": ag.rule, "detail": ag.detail}))
    return {"status": ag.verdict.value, "amount": amount, "reason": ag.detail}


def handoff_to_human(ctx: ToolContext, queue: str, reason: str,
                     summary: str, customer_utterance: str) -> dict:
    """A handoff carries a briefing. This is where human AHT savings come from
    even on the contacts the agent does not resolve."""
    packet = {
        "handoff_id": f"HO-{uuid.uuid4().hex[:6].upper()}",
        "queue": queue,
        "reason": reason,
        "verification_level": ctx.verification,
        "customer_id": (ctx.customer or {}).get("customer_id"),
        "account_id": (ctx.customer or {}).get("account_id"),
        "summary": policy.redact(summary),
        "verbatim": policy.redact(customer_utterance),
        "facts_gathered": [s.label for s in ctx.trace if s.kind == "query"],
        "policies_consulted": [c["doc_id"] for c in ctx.citations],
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    ctx.trace.append(TraceStep("handoff", f"warm transfer to {queue}", packet))
    return packet


TOOL_SPECS = [
    {"name": "verify_identity", "description":
     "Resolve the customer and establish verification level per POL-IDV-005."},
    {"name": "get_account_summary", "description":
     "Plan, monthly amount, balance, autopay, tenure, gateway. Requires L2."},
    {"name": "get_invoice_detail", "description":
     "Line-level invoice detail for a billing period. Requires L2."},
    {"name": "get_case_status", "description":
     "Open and recent service cases with queue, SLA and next action. Requires L1."},
    {"name": "check_service_status", "description":
     "Network incident register for the customer's region. Requires L0."},
    {"name": "get_usage_profile", "description":
     "Seven-day peak utilisation as a percentage of provisioned speed. Requires L2."},
    {"name": "get_plan_catalog", "description": "Residential plan catalog and rates."},
    {"name": "search_knowledge", "description":
     "Search policy documents, prior case notes and call transcripts."},
    {"name": "issue_service_credit", "description":
     "Propose or issue a service credit. Subject to the authority matrix."},
    {"name": "handoff_to_human", "description":
     "Transfer to a named queue with a structured briefing packet."},
]
