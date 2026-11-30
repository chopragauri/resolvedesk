"""Start a graph run and resume it after an interrupt."""

from __future__ import annotations

import time
import uuid
from typing import Any

from langgraph.types import Command

from resolvedesk.clock import wall_now
from resolvedesk.config import get_settings
from resolvedesk.db import session_scope
from resolvedesk.events import append_event
from resolvedesk.graph import build_graph
from resolvedesk.mcp_bridge import bind_server
from resolvedesk.models import AgentRun, Message, Ticket
from resolvedesk.nlu import detect_language


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


async def _save_reply(customer_id: str, ticket_id: str, run_id: str, outcome: dict[str, Any]) -> None:
    async with session_scope("customer", customer_id) as session:
        ticket = await session.get(Ticket, ticket_id)
        run = await session.get(AgentRun, run_id)
        if ticket is not None:
            ticket.status = str(outcome["status"])
            ticket.updated_at = wall_now()
        question = (outcome.get("interrupt") or {}).get("question")
        body = outcome.get("reply") or (question if outcome.get("status") == "waiting_customer" else None)
        if body:
            session.add(
                Message(
                    id=new_id("msg"),
                    ticket_id=ticket_id,
                    author_role="agent",
                    body=str(body),
                    created_at=wall_now(),
                )
            )
        if run is not None:
            run.status = str(outcome["status"])
            run.usage = {
                "steps": outcome.get("steps") or 0,
                "tool_calls": outcome.get("tool_call_count") or 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "token_source": "fake_provider_no_usage" if get_settings().llm_provider == "fake" else "provider",
                "estimated_cost_usd": None,
            }
            if outcome["status"] in {"resolved", "escalated"}:
                run.finished_at = wall_now()


def _snapshot_value(snapshot: Any) -> dict[str, Any]:
    values = snapshot.values or {}
    interrupts: list[Any] = []
    for task in snapshot.tasks or []:
        interrupts.extend(getattr(task, "interrupts", []) or [])
    payload = None
    if interrupts:
        raw = interrupts[0].value
        payload = raw if isinstance(raw, dict) else {"type": "customer_reply", "question": raw}
    status = values.get("status") or "running"
    if payload and payload.get("type") == "approval":
        status = "waiting_approval"
    elif payload and payload.get("type") == "customer_reply":
        status = "waiting_customer"
    return {
        "status": status,
        "interrupt": payload,
        "reply": values.get("reply"),
        "proposal": values.get("proposal"),
        "gate": values.get("gate"),
        "execution": values.get("execution"),
        "steps": values.get("steps"),
        "tool_call_count": values.get("tool_call_count"),
        "language": values.get("language"),
    }


def public_evidence(item: dict[str, Any]) -> dict[str, Any]:
    """Staff timeline facts. Street addresses stay out of the event log."""

    raw = item.get("data")
    data: dict[str, Any] = raw if isinstance(raw, dict) else {}
    kind = str(item.get("kind") or "")
    public: dict[str, Any] = {"id": item.get("id"), "kind": kind}
    if kind in {"order", "summary"}:
        public.update(
            {
                "order_id": data.get("id"),
                "status": data.get("status"),
                "product": data.get("product"),
                "total_cents": data.get("total_cents"),
            }
        )
    elif kind == "shipment":
        public.update(
            {
                "status": data.get("status"),
                "carrier": data.get("carrier"),
                "tracking_number": data.get("tracking_number"),
            }
        )
    elif kind == "payment":
        public.update(
            {
                "paid_cents": data.get("paid_cents"),
                "refunded_cents": data.get("refunded_cents"),
                "remaining_cents": data.get("remaining_cents"),
            }
        )
    elif kind == "policy":
        public.update({"title": data.get("title"), "snippet": data.get("snippet")})
    return public


def _node_summary(partial: Any) -> dict[str, Any]:
    if not isinstance(partial, dict):
        return {}
    summary: dict[str, Any] = {}
    proposal = partial.get("proposal")
    if isinstance(proposal, dict):
        summary["action"] = proposal.get("action")
        summary["order_id"] = proposal.get("order_id")
        summary["amount_cents"] = proposal.get("amount_cents")
        summary["reason_code"] = proposal.get("reason_code")
        summary["policy_citations"] = proposal.get("policy_citations")
        summary["question"] = proposal.get("clarifying_question")
    if isinstance(partial.get("gate"), dict):
        summary["gate"] = partial["gate"]
    if partial.get("reply"):
        summary["reply"] = partial["reply"]
    execution = partial.get("execution")
    if isinstance(execution, dict):
        summary["execution_status"] = execution.get("status")
        summary["amount_cents"] = execution.get("amount_cents")
    if partial.get("status"):
        summary["status"] = partial["status"]
    evidence = partial.get("evidence")
    if isinstance(evidence, list):
        summary["evidence"] = [public_evidence(item) for item in evidence if isinstance(item, dict)]
    return summary


async def _invoke(
    graph: Any,
    payload: Any,
    config: dict[str, Any],
    *,
    run_id: str,
    customer_id: str,
) -> dict[str, Any]:
    last = time.perf_counter()
    async for update in graph.astream(payload, config, stream_mode="updates"):
        elapsed_ms = round((time.perf_counter() - last) * 1000, 1)
        last = time.perf_counter()
        if not isinstance(update, dict):
            continue
        for node, partial in update.items():
            body = {"node": node, "latency_ms": elapsed_ms, **_node_summary(partial)}
            await append_event(run_id, customer_id, "node", body)
    snapshot = await graph.aget_state(config)
    outcome = _snapshot_value(snapshot)
    if outcome["interrupt"]:
        await append_event(
            run_id,
            customer_id,
            "interrupt",
            {"type": outcome["interrupt"].get("type"), "latency_ms": 0},
        )
    return outcome


async def start_run(
    customer_id: str,
    message: str,
    *,
    checkpointer: Any,
    ticket_id: str | None = None,
    skip_gate: bool = False,
) -> dict[str, Any]:
    run_id = new_id("run")
    created_ticket = ticket_id is None
    ticket_id = ticket_id or new_id("tkt")
    async with session_scope("customer", customer_id) as session:
        if created_ticket:
            session.add(
                Ticket(
                    id=ticket_id,
                    customer_id=customer_id,
                    status="open",
                    subject=message.strip()[:180] or "Support request",
                    language=detect_language(message),
                    created_at=wall_now(),
                    updated_at=wall_now(),
                )
            )
            await session.flush()
        session.add(
            Message(
                id=new_id("msg"),
                ticket_id=ticket_id,
                author_role="customer",
                body=message,
                created_at=wall_now(),
            )
        )
        session.add(
            AgentRun(
                id=run_id,
                ticket_id=ticket_id,
                customer_id=customer_id,
                thread_id=run_id,
                status="running",
                prompt_version=get_settings().prompt_version,
                provider=get_settings().llm_provider,
                model_name=get_settings().llm_model or "fake",
                usage={},
                started_at=wall_now(),
            )
        )
    bind_server(customer_id)
    graph = build_graph(checkpointer)
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": get_settings().max_steps + 8}
    outcome = await _invoke(
        graph,
        {
            "run_id": run_id,
            "customer_id": customer_id,
            "message": message,
            "steps": 0,
            "evidence": [],
            "tool_call_count": 0,
            "skip_gate": skip_gate,
        },
        config,
        run_id=run_id,
        customer_id=customer_id,
    )
    outcome["run_id"] = run_id
    outcome["ticket_id"] = ticket_id
    await _save_reply(customer_id, ticket_id, run_id, outcome)
    return outcome


async def resume_run(
    run_id: str,
    customer_id: str,
    value: Any,
    *,
    checkpointer: Any,
    ticket_id: str,
) -> dict[str, Any]:
    bind_server(customer_id)
    graph = build_graph(checkpointer)
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": get_settings().max_steps + 8}
    outcome = await _invoke(
        graph,
        Command(resume=value),
        config,
        run_id=run_id,
        customer_id=customer_id,
    )
    outcome["run_id"] = run_id
    outcome["ticket_id"] = ticket_id
    await _save_reply(customer_id, ticket_id, run_id, outcome)
    return outcome
