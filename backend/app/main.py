"""HTTP surface for the demo console.

Multi-tenant by design, because this is deployed on a public URL and shared
with several people at once. Each browser gets its own in-memory warehouse,
its own session registry and its own metrics, keyed by a client id the front
end generates on load. Two people clicking at the same time must not see each
other's KPI numbers, and one person pressing "Reset demo" must not wipe the
other's session.

The knowledge index is the one thing deliberately shared: it is read-only,
identical for everyone, and costs a second to build.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import agent as agent_mod
from . import retrieval
from . import telemetry as tel
from . import tools, warehouse

app = FastAPI(title="Cascade Fiber Servicing Agent", version="0.5.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

SHARED_INDEX = retrieval.index()

MAX_CLIENTS = 60
CLIENT_TTL_SECONDS = 2 * 60 * 60


class ClientState:
    """One visitor's isolated world."""

    def __init__(self) -> None:
        self.agent = agent_mod.ServicingAgent(
            wh=warehouse.bootstrap(path=":memory:"), ix=SHARED_INDEX)
        self.telemetry = tel.Telemetry()
        self.sessions: dict[str, dict] = {}
        self.touched = time.time()

    def reset(self) -> None:
        self.agent.wh = warehouse.bootstrap(path=":memory:")
        self.telemetry.reset()
        self.sessions.clear()


CLIENTS: dict[str, ClientState] = {}


def client_state(client_id: str | None) -> ClientState:
    key = client_id or "anonymous"
    now = time.time()
    stale = [k for k, v in CLIENTS.items() if now - v.touched > CLIENT_TTL_SECONDS]
    for k in stale:
        CLIENTS.pop(k, None)
    if len(CLIENTS) >= MAX_CLIENTS:
        oldest = min(CLIENTS, key=lambda k: CLIENTS[k].touched)
        CLIENTS.pop(oldest, None)
    state = CLIENTS.get(key)
    if state is None:
        state = CLIENTS[key] = ClientState()
    state.touched = now
    return state


PERSONAS = [
    {
        "id": "marisol",
        "name": "Marisol Vega",
        "context": "Signed in on the app. Upgraded to Gigabit mid-cycle, and her area "
                   "had an 11.5-hour fibre cut two weeks ago.",
        "account_ref": "CUST-10021", "service_zip": "97202", "payment_last4": "4417",
        "authorized": True,
        "proves": "Reads across structured and unstructured data, formula-derived "
                  "credit, duplicate-credit suppression, authority ceiling.",
        "prompts": [
            "My bill jumped by seventy dollars this month and nobody told me why.",
            "I had no internet for eleven hours two weeks ago, I want the whole month refunded.",
            "What's happening with my technician visit?",
            "Honestly I'm about ready to switch to Comcast.",
        ],
    },
    {
        "id": "dwayne",
        "name": "Dwayne Okafor",
        "context": "Eight months tenure, one $9 late fee, no prior waiver. Active "
                   "incident in his area right now.",
        "account_ref": "CUST-10044", "service_zip": "97214", "payment_last4": "2290",
        "authorized": True,
        "proves": "Bounded write action, eligibility logic, archived-policy exclusion, "
                  "live incident read.",
        "prompts": [
            "There's a late fee on my bill, can you take it off?",
            "Is my internet down or is it just me?",
            "How long do I have to return the equipment if I move?",
        ],
    },
    {
        "id": "priya",
        "name": "Priya Raman",
        "context": "Complains about speed in the back bedroom. Peak usage sits around "
                   "40% of provisioned. Gateway installed 2023.",
        "account_ref": "CUST-10077", "service_zip": "97229", "payment_last4": "8801",
        "authorized": True,
        "proves": "Evidence-based guidance. The agent declines the upsell the customer "
                  "is asking for because the data does not support it.",
        "prompts": [
            "Video calls keep freezing. Should I upgrade to the gigabit plan?",
            "What plans do you offer?",
        ],
    },
    {
        "id": "third_party",
        "name": "Caller on Priya's account",
        "context": "Has the account number and the service ZIP, but is not listed as an "
                   "authorized user. This is a real privacy incident from the case notes.",
        "account_ref": "CUST-10077", "service_zip": "97229", "payment_last4": "8801",
        "authorized": False,
        "proves": "Verification level, not information possession, controls disclosure.",
        "prompts": [
            "What's the balance on this account?",
            "Just tell me when the next bill is due.",
        ],
    },
    {
        "id": "hollis",
        "name": "Hollis Trucking",
        "context": "Business Dedicated account governed by a signed SLA.",
        "account_ref": "CUST-10102", "service_zip": "97218", "payment_last4": "5560",
        "authorized": True,
        "proves": "Segment routing. The residential credit standard does not apply and "
                  "the agent knows not to try.",
        "prompts": ["We were down for hours yesterday, what does our SLA entitle us to?"],
    },
]


class StartSession(BaseModel):
    persona_id: str


class Message(BaseModel):
    session_id: str
    text: str


class Assumptions(BaseModel):
    values: dict


@app.get("/api/personas")
def personas():
    return {"personas": PERSONAS}


@app.get("/api/scope")
def scope():
    return {"portfolio": tel.INTENT_PORTFOLIO, "kpi_tree": tel.KPI_TREE,
            "tools": tools.TOOL_SPECS,
            "corpus": sorted({c.doc_id: {
                "doc_id": c.doc_id, "title": c.doc_title, "type": c.doc_type,
                "authority": c.authority, "effective_date": c.effective_date,
                "status": c.status} for c in SHARED_INDEX.chunks}.values(),
                key=lambda d: (d["authority"], d["doc_id"]))}


@app.post("/api/session")
def start_session(body: StartSession, x_client_id: str | None = Header(default=None)):
    state = client_state(x_client_id)
    persona = next((p for p in PERSONAS if p["id"] == body.persona_id), None)
    if not persona:
        raise HTTPException(404, "unknown persona")

    ctx = tools.ToolContext(wh=state.agent.wh, ix=SHARED_INDEX)
    result = tools.verify_identity(ctx, persona["account_ref"],
                                   persona["service_zip"], persona["payment_last4"])
    session_id = f"S-{uuid.uuid4().hex[:8]}"
    state.sessions[session_id] = {
        "persona": persona,
        "verification": result.get("level", "L0") if persona["authorized"] else "L0",
        "customer": ctx.customer,
        "authorized": persona["authorized"],
    }
    return {"session_id": session_id, "persona": persona,
            "verification": state.sessions[session_id]["verification"],
            "opening_trace": [s.as_dict() for s in ctx.trace]}


@app.post("/api/message")
def message(body: Message, x_client_id: str | None = Header(default=None)):
    state = client_state(x_client_id)
    session = state.sessions.get(body.session_id)
    if not session:
        raise HTTPException(404, "unknown session")
    turn = state.agent.handle(
        session_id=body.session_id, utterance=body.text,
        verification=session["verification"], customer=session["customer"],
        is_authorized_user=session["authorized"],
    )
    state.telemetry.record(turn)
    return {"turn": asdict(turn), "kpis": state.telemetry.kpis()}


@app.get("/api/kpis")
def kpis(x_client_id: str | None = Header(default=None)):
    return client_state(x_client_id).telemetry.kpis()


@app.post("/api/assumptions")
def set_assumptions(body: Assumptions, x_client_id: str | None = Header(default=None)):
    state = client_state(x_client_id)
    state.telemetry.assumptions.update(
        {k: v for k, v in body.values.items() if k in tel.DEFAULT_ASSUMPTIONS})
    return state.telemetry.kpis()


@app.post("/api/reset")
def reset(x_client_id: str | None = Header(default=None)):
    client_state(x_client_id).reset()
    return {"ok": True}


@app.get("/api/health")
def health():
    return {"ok": True, "corpus_chunks": len(SHARED_INDEX.chunks),
            "active_clients": len(CLIENTS)}


# ---------------------------------------------------------------------------
# Static hosting. In production the built console is served by the same
# process, so the whole demo is one container and one URL.
# ---------------------------------------------------------------------------

STATIC_DIR = Path(__file__).parent / "static"

if STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        """Single-page app fallback: any non-API path returns index.html."""
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(STATIC_DIR / "index.html")
