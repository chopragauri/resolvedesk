"""HTTP routes for tickets, runs, approvals, and the event stream."""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from resolvedesk.auth import Actor, decode_token, encode_dev_token
from resolvedesk.clock import wall_now
from resolvedesk.config import get_settings
from resolvedesk.db import session_scope
from resolvedesk.events import list_events
from resolvedesk.models import AgentRun, Customer, Message, Ticket
from resolvedesk.runs import resume_run, start_run

router = APIRouter()


class LoginIn(BaseModel):
    email: str


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    ticket_id: str | None = None


class ApprovalIn(BaseModel):
    decision: Literal["approve", "reject", "escalate"]
    edited_amount_cents: int | None = Field(default=None, ge=0)
    reason: str = ""


class ReplyIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class MessageOut(BaseModel):
    ticket_id: str
    run_id: str
    status: str
    reply: str | None = None
    interrupt: dict[str, Any] | None = None


def install(app: FastAPI) -> None:
    app.include_router(router)
    if get_settings().dev_login_allowed():
        local = APIRouter()
        local.add_api_route("/auth/dev/login", dev_login, methods=["POST"])
        app.include_router(local)


def _scope(actor: Actor) -> tuple[str, str]:
    if actor.role in {"agent", "supervisor"}:
        return actor.role, actor.id
    return "customer", actor.id


async def dev_login(body: LoginIn) -> dict[str, Any]:
    async with session_scope("service", "") as session:
        customer = await session.scalar(select(Customer).where(Customer.email == body.email))
        if customer is None:
            raise HTTPException(status_code=404, detail="unknown email")
        actor = Actor(customer.id, customer.role, customer.email)
        profile = {
            "id": customer.id,
            "email": customer.email,
            "full_name": customer.full_name,
            "role": customer.role,
            "locale": customer.locale,
        }
    return {"token": encode_dev_token(actor), "customer": profile}


@router.get("/me")
async def me(request: Request) -> dict[str, Any]:
    return await read_me(await _actor(request))


async def read_me(actor: Actor) -> dict[str, Any]:
    async with session_scope(*_scope(actor)) as session:
        customer = await session.get(Customer, actor.id)
    if customer is None:
        raise HTTPException(status_code=404, detail="unknown account")
    return {
        "id": customer.id,
        "email": customer.email,
        "full_name": customer.full_name,
        "role": customer.role,
        "locale": customer.locale,
    }


def _ticket_dict(ticket: Ticket) -> dict[str, Any]:
    return {
        "id": ticket.id,
        "customer_id": ticket.customer_id,
        "status": ticket.status,
        "subject": ticket.subject,
        "language": ticket.language,
        "updated_at": ticket.updated_at.isoformat(),
    }


@router.get("/tickets")
async def list_tickets(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
) -> dict[str, Any]:
    actor = await _actor(request)
    role, customer_id = _scope(actor)
    async with session_scope(role, customer_id) as session:
        query = select(Ticket).order_by(Ticket.updated_at.desc(), Ticket.id.desc()).limit(limit + 1)
        if actor.role == "customer":
            query = query.where(Ticket.customer_id == actor.id)
        if cursor:
            stamp, ticket_id = cursor.split("|", 1)
            from datetime import datetime

            stamp_at = datetime.fromisoformat(stamp)
            query = query.where(
                (Ticket.updated_at < stamp_at) | ((Ticket.updated_at == stamp_at) & (Ticket.id < ticket_id))
            )
        rows = list((await session.scalars(query)).all())
    page = rows[:limit]
    next_cursor = None
    if len(rows) > limit and page:
        last = page[-1]
        next_cursor = f"{last.updated_at.isoformat()}|{last.id}"
    return {"items": [_ticket_dict(row) for row in page], "next_cursor": next_cursor}


@router.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: str, request: Request) -> dict[str, Any]:
    actor = await _actor(request)
    role, customer_id = _scope(actor)
    async with session_scope(role, customer_id) as session:
        ticket = await session.get(Ticket, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=404, detail="ticket not found")
        if actor.role == "customer" and ticket.customer_id != actor.id:
            raise HTTPException(status_code=404, detail="ticket not found")
        messages = list(
            (
                await session.scalars(
                    select(Message).where(Message.ticket_id == ticket_id).order_by(Message.created_at, Message.id)
                )
            ).all()
        )
        runs = list(
            (
                await session.scalars(
                    select(AgentRun).where(AgentRun.ticket_id == ticket_id).order_by(AgentRun.started_at)
                )
            ).all()
        )
    return {
        **_ticket_dict(ticket),
        "messages": [
            {
                "id": row.id,
                "author_role": row.author_role,
                "body": row.body,
                "created_at": row.created_at.isoformat(),
            }
            for row in messages
        ],
        "runs": [{"id": row.id, "status": row.status} for row in runs],
    }


async def _too_many(customer_id: str) -> bool:
    settings = get_settings()
    cutoff = wall_now() - timedelta(seconds=settings.rate_limit_window_seconds)
    async with session_scope("customer", customer_id) as session:
        count = await session.scalar(
            select(func.count())
            .select_from(Message)
            .join(Ticket, Ticket.id == Message.ticket_id)
            .where(
                Ticket.customer_id == customer_id,
                Message.author_role == "customer",
                Message.created_at >= cutoff,
            )
        )
    return int(count or 0) >= settings.rate_limit_messages


@router.post("/messages", response_model=MessageOut)
async def post_message(body: MessageIn, request: Request) -> MessageOut:
    actor = await _actor(request)
    if actor.role != "customer":
        raise HTTPException(status_code=403, detail="customers send messages")
    if body.ticket_id:
        async with session_scope("customer", actor.id) as session:
            ticket = await session.get(Ticket, body.ticket_id)
            if ticket is None or ticket.customer_id != actor.id:
                raise HTTPException(status_code=404, detail="ticket not found")
    if await _too_many(actor.id):
        raise HTTPException(status_code=429, detail="rate limit")
    outcome = await start_run(
        actor.id,
        body.body,
        checkpointer=request.app.state.checkpointer,
        ticket_id=body.ticket_id,
    )
    return MessageOut(
        ticket_id=outcome["ticket_id"],
        run_id=outcome["run_id"],
        status=outcome["status"],
        reply=outcome.get("reply"),
        interrupt=outcome.get("interrupt"),
    )


@router.get("/runs/{run_id}")
async def get_run(run_id: str, request: Request) -> dict[str, Any]:
    actor = await _actor(request)
    run = await _load_run(actor, run_id)
    return {"id": run.id, "ticket_id": run.ticket_id, "status": run.status, "customer_id": run.customer_id}


@router.get("/runs/{run_id}/events")
async def stream_events(run_id: str, request: Request) -> StreamingResponse:
    actor = await _actor(request)
    await _load_run(actor, run_id)
    header = request.headers.get("last-event-id") or request.query_params.get("after") or "0"
    try:
        after = int(header)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="bad event id") from exc

    async def generate() -> Any:
        role, customer_id = _scope(actor)
        rows = await list_events(run_id, role, customer_id, after)
        for row in rows:
            payload = _visible_payload(row.payload, actor)
            data = json.dumps({"seq": row.seq, "type": row.event_type, **payload}, default=str)
            yield f"id: {row.seq}\nevent: {row.event_type}\ndata: {data}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@router.post("/runs/{run_id}/approval")
async def post_approval(run_id: str, body: ApprovalIn, request: Request) -> dict[str, Any]:
    actor = await _actor(request)
    if actor.role not in {"agent", "supervisor"}:
        raise HTTPException(status_code=403, detail="staff only")
    run = await _load_run(actor, run_id)
    if run.status != "waiting_approval":
        raise HTTPException(status_code=409, detail="run is not waiting for approval")
    graph_state = await _graph_values(request, run_id)
    proposal = graph_state.get("proposal") or {}
    amount = body.edited_amount_cents
    if amount is None:
        amount = proposal.get("amount_cents")
    limit = get_settings().agent_refund_limit_cents
    if (
        actor.role == "agent"
        and isinstance(amount, int)
        and amount > limit
        and proposal.get("action") in {"issue_refund", "cancel_order"}
    ):
        raise HTTPException(status_code=403, detail="supervisor approval required")
    outcome = await resume_run(
        run_id,
        run.customer_id,
        {
            "decision": body.decision,
            "edited_amount_cents": body.edited_amount_cents,
            "reason": body.reason,
            "actor_id": actor.id,
        },
        checkpointer=request.app.state.checkpointer,
        ticket_id=run.ticket_id,
    )
    return {"run_id": run_id, "status": outcome["status"], "reply": outcome.get("reply")}


@router.post("/runs/{run_id}/reply", response_model=MessageOut)
async def post_customer_reply(run_id: str, body: ReplyIn, request: Request) -> MessageOut:
    actor = await _actor(request)
    if actor.role != "customer":
        raise HTTPException(status_code=403, detail="customers reply")
    run = await _load_run(actor, run_id)
    if run.customer_id != actor.id or run.status != "waiting_customer":
        raise HTTPException(status_code=409, detail="run is not waiting for a customer reply")
    async with session_scope("customer", actor.id) as session:
        from uuid import uuid4

        session.add(
            Message(
                id=f"msg_{uuid4().hex[:12]}",
                ticket_id=run.ticket_id,
                author_role="customer",
                body=body.body,
                created_at=wall_now(),
            )
        )
    outcome = await resume_run(
        run_id,
        actor.id,
        body.body,
        checkpointer=request.app.state.checkpointer,
        ticket_id=run.ticket_id,
    )
    return MessageOut(
        ticket_id=run.ticket_id,
        run_id=run_id,
        status=outcome["status"],
        reply=outcome.get("reply"),
        interrupt=outcome.get("interrupt"),
    )


async def _actor(request: Request) -> Actor:
    authorization = request.headers.get("authorization")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing token")
    return decode_token(authorization.split(" ", 1)[1].strip())


async def _load_run(actor: Actor, run_id: str) -> AgentRun:
    role, customer_id = _scope(actor)
    async with session_scope(role, customer_id) as session:
        run = await session.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    if actor.role == "customer" and run.customer_id != actor.id:
        raise HTTPException(status_code=404, detail="run not found")
    return run


async def _graph_values(request: Request, run_id: str) -> dict[str, Any]:
    from resolvedesk.graph import build_graph

    graph = build_graph(request.app.state.checkpointer)
    snapshot = await graph.aget_state({"configurable": {"thread_id": run_id}})
    values = snapshot.values or {}
    return dict(values)


_ROOT = Path(__file__).resolve().parents[4]
_DEMO = _ROOT / "demos"
_REPORT = _ROOT / "evals" / "reports" / "latest.json"


class EvalIn(BaseModel):
    split: Literal["dev", "heldout", "adversarial"] = "heldout"


@router.get("/evals/report")
async def eval_report() -> dict[str, Any]:
    if not _REPORT.exists():
        return {"status": "not run"}
    return json.loads(_REPORT.read_text(encoding="utf-8"))


@router.post("/evals")
async def start_eval(body: EvalIn, request: Request) -> dict[str, str]:
    actor = await _actor(request)
    if actor.role not in {"agent", "supervisor"}:
        raise HTTPException(status_code=403, detail="staff only")
    if getattr(request.app.state, "eval_task", None) and not request.app.state.eval_task.done():
        raise HTTPException(status_code=409, detail="an eval is already running")

    async def _run() -> None:
        from evals.harness import run_split
        from resolvedesk.config import get_settings

        settings = get_settings()
        report = await run_split(body.split)
        report["status"] = "complete"
        report["provider"] = settings.llm_provider
        report["model"] = settings.llm_model or "fake"
        report["live_provider"] = "not run" if settings.llm_provider == "fake" else settings.llm_provider
        _REPORT.parent.mkdir(parents=True, exist_ok=True)
        _REPORT.write_text(json.dumps(report), encoding="utf-8")

    request.app.state.eval_task = asyncio.create_task(_run())
    return {"status": "started", "split": body.split}


@router.get("/demo/runs")
async def demo_index() -> dict[str, Any]:
    runs = []
    if _DEMO.exists():
        for path in sorted(_DEMO.glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            runs.append({"id": payload["id"], "title": payload["title"], "language": payload.get("language")})
    return {"items": runs}


@router.get("/demo/runs/{run_id}")
async def demo_run(run_id: str) -> dict[str, Any]:
    if "/" in run_id or "\\" in run_id or ".." in run_id:
        raise HTTPException(status_code=404, detail="demo not found")
    path = _DEMO / f"{run_id}.json"
    if not path.exists() or not path.resolve().is_relative_to(_DEMO.resolve()):
        raise HTTPException(status_code=404, detail="demo not found")
    return json.loads(path.read_text(encoding="utf-8"))


def _visible_payload(payload: dict[str, Any], actor: Actor) -> dict[str, Any]:
    if actor.role != "customer":
        return payload
    allowed = {
        "node",
        "latency_ms",
        "status",
        "reply",
        "type",
        "action",
        "order_id",
        "amount_cents",
        "question",
    }
    return {key: value for key, value in payload.items() if key in allowed}
