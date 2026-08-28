"""Structured-data access layer.

The engagement target is Snowflake. Everything the agent needs from the
warehouse goes through the `Warehouse` protocol below, so the production
adapter is a drop-in swap: same method signatures, same row shapes, same
SQL text. `SqliteWarehouse` is the demo implementation and seeds a small
synthetic Cascade Fiber dataset on first run.

Design note worth defending in a review: the agent never writes SQL. It
calls named, parameterised query methods with a fixed result contract.
That is what makes the surface auditable, cacheable, cost-bounded and
safe to expose to a model. Text-to-SQL against a production warehouse is
the fastest way to lose a security review.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

DB_PATH = Path(__file__).parent / "cascade_demo.db"

SCHEMA = """
CREATE TABLE customer (
    customer_id TEXT PRIMARY KEY,
    full_name TEXT, email TEXT, phone TEXT, service_zip TEXT,
    segment TEXT, tenure_months INTEGER, region TEXT,
    payment_last4 TEXT, authorized_users TEXT
);
CREATE TABLE account (
    account_id TEXT PRIMARY KEY, customer_id TEXT, plan_code TEXT,
    monthly_amount REAL, balance REAL, status TEXT,
    autopay INTEGER, next_bill_date TEXT, term_end_date TEXT,
    gateway_model TEXT, gateway_installed TEXT
);
CREATE TABLE plan_catalog (
    plan_code TEXT PRIMARY KEY, plan_name TEXT,
    downstream_mbps INTEGER, standard_rate REAL
);
CREATE TABLE invoice_line (
    line_id TEXT PRIMARY KEY, account_id TEXT, period TEXT,
    description TEXT, amount REAL, line_type TEXT
);
CREATE TABLE invoice (
    invoice_id TEXT PRIMARY KEY, account_id TEXT, period TEXT,
    total REAL, status TEXT, due_date TEXT
);
CREATE TABLE service_case (
    case_id TEXT PRIMARY KEY, customer_id TEXT, subject TEXT,
    case_type TEXT, status TEXT, opened_at TEXT, sla_due TEXT,
    last_update TEXT, owner_queue TEXT, next_action TEXT
);
CREATE TABLE network_incident (
    incident_id TEXT PRIMARY KEY, region TEXT, started_at TEXT,
    restored_at TEXT, status TEXT, premises_affected INTEGER, cause TEXT
);
CREATE TABLE usage_daily (
    account_id TEXT, usage_date TEXT, peak_pct_provisioned REAL
);
CREATE TABLE adjustment (
    adjustment_id TEXT PRIMARY KEY, account_id TEXT, amount REAL,
    reason_code TEXT, issued_at TEXT, issued_by TEXT, incident_id TEXT
);
"""


def _d(days: int) -> str:
    return (date(2026, 8, 25) + timedelta(days=days)).isoformat()


SEED: dict[str, list[tuple]] = {
    "customer": [
        ("CUST-10021", "Marisol Vega", "m.vega@example.com", "503-555-0142", "97202",
         "residential", 31, "PDX-SELLWOOD", "4417", "Marisol Vega"),
        ("CUST-10044", "Dwayne Okafor", "d.okafor@example.com", "503-555-0188", "97214",
         "residential", 8, "PDX-BUCKMAN", "2290", "Dwayne Okafor"),
        ("CUST-10077", "Priya Raman", "p.raman@example.com", "971-555-0119", "97229",
         "residential", 47, "PDX-BETHANY", "8801", "Priya Raman;Arun Raman"),
        ("CUST-10102", "Hollis Trucking LLC", "ap@hollistruck.example.com", "503-555-0170", "97218",
         "business", 62, "PDX-CULLY", "5560", "Gene Hollis"),
    ],
    "plan_catalog": [
        ("FIB-300", "Essential 300", 300, 55.0),
        ("FIB-600", "Everyday 600", 600, 70.0),
        ("FIB-1G", "Gigabit 1000", 1000, 90.0),
        ("FIB-2G", "Gigabit 2000", 2000, 130.0),
        ("BIZ-DED", "Business Dedicated", 1000, 310.0),
    ],
    "account": [
        ("ACCT-55021", "CUST-10021", "FIB-1G", 90.0, 161.42, "active", 1, _d(9), _d(240),
         "CF-GW7", "2024-02-11"),
        ("ACCT-55044", "CUST-10044", "FIB-300", 55.0, 64.00, "active", 0, _d(3), _d(410),
         "CF-GW7", "2025-11-02"),
        ("ACCT-55077", "CUST-10077", "FIB-600", 70.0, 0.00, "active", 1, _d(14), None,
         "CF-GW5", "2023-01-19"),
        ("ACCT-55102", "CUST-10102", "BIZ-DED", 310.0, 310.00, "active", 1, _d(6), _d(120),
         "CF-BZ2", "2024-08-30"),
    ],
    "invoice": [
        ("INV-77201", "ACCT-55021", "2026-08", 161.42, "open", _d(9)),
        ("INV-77190", "ACCT-55021", "2026-07", 90.00, "paid", _d(-21)),
        ("INV-77244", "ACCT-55044", "2026-08", 64.00, "past_due", _d(-7)),
        ("INV-77266", "ACCT-55077", "2026-08", 70.00, "open", _d(14)),
    ],
    "invoice_line": [
        ("L-1", "ACCT-55021", "2026-08", "Credit, unused portion of Essential 300 (Aug 1-14)", -25.67, "proration_credit"),
        ("L-2", "ACCT-55021", "2026-08", "Gigabit 1000, partial month (Aug 14-31)", 51.29, "proration_charge"),
        ("L-3", "ACCT-55021", "2026-08", "Gigabit 1000, monthly service in advance (Sep)", 90.00, "recurring"),
        ("L-4", "ACCT-55021", "2026-08", "Mesh extender", 10.00, "recurring"),
        ("L-5", "ACCT-55021", "2026-08", "Taxes and regulatory fees", 35.80, "tax"),
        ("L-6", "ACCT-55044", "2026-08", "Essential 300, monthly service", 55.00, "recurring"),
        ("L-7", "ACCT-55044", "2026-08", "Late payment fee", 9.00, "fee"),
        ("L-8", "ACCT-55077", "2026-08", "Everyday 600, monthly service", 70.00, "recurring"),
    ],
    "service_case": [
        ("CASE-91204", "CUST-10021", "Intermittent dropouts, rear of house", "technical",
         "in_progress", _d(-6), _d(2), _d(-1), "Field Dispatch",
         "Technician visit scheduled, window 8am-12pm"),
        ("CASE-91388", "CUST-10044", "Disputed late fee", "billing",
         "open", _d(-2), _d(3), _d(-2), "Billing Care", "Awaiting first review"),
        ("CASE-91401", "CUST-10077", "Speed complaint, back bedroom", "technical",
         "resolved", _d(-30), _d(-27), _d(-24), "Tier 1", "Mesh extender recommended, declined"),
    ],
    "network_incident": [
        ("INC-4471", "PDX-SELLWOOD", _d(-11) + "T02:10:00", _d(-11) + "T13:40:00",
         "restored", 1840, "Fiber cut, third-party excavation"),
        ("INC-4502", "PDX-BUCKMAN", _d(0) + "T06:05:00", None, "active", 310,
         "Upstream transport degradation"),
    ],
    "usage_daily": [
        ("ACCT-55021", _d(-i), v) for i, v in enumerate([81.0, 78.5, 84.2, 76.9, 88.1, 72.4, 79.0])
    ] + [
        ("ACCT-55077", _d(-i), v) for i, v in enumerate([38.0, 41.2, 44.9, 36.5, 39.8, 42.1, 40.0])
    ],
    "adjustment": [
        ("ADJ-3301", "ACCT-55021", 1.44, "OUTAGE_SLA", _d(-4) + "T09:00:00",
         "automated_batch", "INC-4471"),
    ],
}


@dataclass
class QueryResult:
    """Every warehouse read returns rows plus the SQL that produced them.

    The SQL text is surfaced in the UI trace. Reviewers who do not trust an
    agent will trust a query they can read.
    """

    sql: str
    params: dict[str, Any]
    rows: list[dict[str, Any]]


class Warehouse(Protocol):
    def query(self, sql: str, params: dict[str, Any]) -> QueryResult: ...


class SqliteWarehouse:
    def __init__(self, path: Path | str = DB_PATH, reset: bool = False) -> None:
        self.path = path
        # ":memory:" gives every visitor to the hosted demo their own isolated
        # copy of the warehouse. Credits issued by one person must not change
        # what another person sees.
        in_memory = str(path) == ":memory:"
        if not in_memory:
            path = Path(path)
            if reset and path.exists():
                path.unlink()
        fresh = in_memory or not Path(path).exists()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        if fresh:
            self._build()

    def _build(self) -> None:
        self.conn.executescript(SCHEMA)
        for table, rows in SEED.items():
            if not rows:
                continue
            placeholders = ",".join("?" * len(rows[0]))
            self.conn.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
        self.conn.commit()

    def query(self, sql: str, params: dict[str, Any] | None = None) -> QueryResult:
        params = params or {}
        cur = self.conn.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]
        return QueryResult(sql=" ".join(sql.split()), params=params, rows=rows)

    def execute(self, sql: str, params: dict[str, Any]) -> None:
        self.conn.execute(sql, params)
        self.conn.commit()


# ---------------------------------------------------------------------------
# Named queries. The agent's tools call these; the model never composes SQL.
# ---------------------------------------------------------------------------

Q_CUSTOMER_BY_REF = """
SELECT c.customer_id, c.full_name, c.service_zip, c.payment_last4,
       c.authorized_users, c.tenure_months, c.segment, c.region,
       a.account_id, a.plan_code, a.monthly_amount, a.balance, a.status,
       a.autopay, a.next_bill_date, a.term_end_date,
       a.gateway_model, a.gateway_installed
FROM customer c JOIN account a ON a.customer_id = c.customer_id
WHERE c.customer_id = :ref OR a.account_id = :ref OR c.phone = :ref
"""

Q_INVOICE_LINES = """
SELECT description, amount, line_type
FROM invoice_line WHERE account_id = :account_id AND period = :period
ORDER BY line_id
"""

Q_INVOICE_HEADER = """
SELECT invoice_id, period, total, status, due_date
FROM invoice WHERE account_id = :account_id ORDER BY period DESC LIMIT 2
"""

Q_CASES = """
SELECT case_id, subject, case_type, status, opened_at, sla_due,
       last_update, owner_queue, next_action
FROM service_case WHERE customer_id = :customer_id ORDER BY opened_at DESC
"""

Q_INCIDENT_FOR_REGION = """
SELECT incident_id, region, started_at, restored_at, status,
       premises_affected, cause
FROM network_incident WHERE region = :region ORDER BY started_at DESC LIMIT 1
"""

Q_USAGE = """
SELECT ROUND(AVG(peak_pct_provisioned), 1) AS avg_peak_pct,
       COUNT(*) AS days_observed,
       SUM(CASE WHEN peak_pct_provisioned > 70 THEN 1 ELSE 0 END) AS days_over_70
FROM usage_daily WHERE account_id = :account_id
"""

Q_PLANS = "SELECT plan_code, plan_name, downstream_mbps, standard_rate FROM plan_catalog"

Q_ADJUSTMENTS = """
SELECT adjustment_id, amount, reason_code, issued_at, incident_id
FROM adjustment WHERE account_id = :account_id ORDER BY issued_at DESC
"""


def bootstrap(reset: bool = False, path: Path | str = DB_PATH) -> SqliteWarehouse:
    return SqliteWarehouse(path=path, reset=reset)


if __name__ == "__main__":
    wh = bootstrap(reset=True)
    print("seeded", DB_PATH)
    print(wh.query(Q_CUSTOMER_BY_REF, {"ref": "CUST-10021"}).rows)
