"""Seed, full-text search, row level security, and idempotent writes."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select, text

from resolvedesk.clock import now
from resolvedesk.db import session_scope
from resolvedesk.models import AgentRun, Order, Refund, Ticket
from resolvedesk.store import (
    apply_action,
    get_order,
    idempotency_key,
    list_orders,
    reset_transactional_state,
    search_policy,
)


@pytest.fixture
async def seeded() -> None:
    await reset_transactional_state()


@pytest.mark.asyncio
async def test_customer_sees_only_own_orders(seeded: None) -> None:
    async with session_scope("customer", "cust_aarav") as session:
        orders = await list_orders(session, "cust_aarav")
        hidden = await get_order(session, "cust_aarav", "ord_priya_saree")
    assert orders
    assert {row["id"].startswith("ord_aarav_") for row in orders} == {True}
    assert hidden is None


@pytest.mark.asyncio
async def test_rls_hides_other_customers_rows(seeded: None) -> None:
    async with session_scope("customer", "cust_priya") as session:
        count = await session.scalar(select(func.count()).select_from(Order).where(Order.id == "ord_aarav_hoodie"))
    assert count == 0


@pytest.mark.asyncio
async def test_policy_search_finds_return_window(seeded: None) -> None:
    async with session_scope("customer", "cust_aarav") as session:
        hits = await search_policy(session, "return window refund")
    assert any(hit["slug"] == "returns" for hit in hits)
    assert all(hit["evidence_id"].startswith("policy:") for hit in hits)


async def _parent_run(session: object, run_id: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    assert isinstance(session, AsyncSession)
    session.add(
        Ticket(
            id=f"t_{run_id}",
            customer_id="cust_aarav",
            status="open",
            subject="refund",
            language="en",
            created_at=now(),
            updated_at=now(),
        )
    )
    await session.flush()
    session.add(
        AgentRun(
            id=run_id,
            ticket_id=f"t_{run_id}",
            customer_id="cust_aarav",
            thread_id=run_id,
            status="running",
            prompt_version="test",
            provider="fake",
            model_name="fake",
            usage={},
            started_at=now(),
        )
    )
    await session.flush()


@pytest.mark.asyncio
async def test_duplicate_refund_write_is_idempotent(seeded: None) -> None:
    proposal = {
        "action": "issue_refund",
        "order_id": "ord_aarav_hoodie",
        "amount_cents": 249900,
        "confidence": 0.9,
        "policy_citations": ["policy:returns"],
        "evidence_ids": ["order:ord_aarav_hoodie", "policy:returns", "payment:ord_aarav_hoodie"],
    }
    seen = set(proposal["evidence_ids"])
    async with session_scope("customer", "cust_aarav") as session:
        await _parent_run(session, "run_once")
        first = await apply_action(
            session,
            run_id="run_once",
            proposal=proposal,
            customer_id="cust_aarav",
            seen_evidence=seen,
            min_confidence=0.6,
            return_window_days=30,
        )
        second = await apply_action(
            session,
            run_id="run_once",
            proposal=proposal,
            customer_id="cust_aarav",
            seen_evidence=seen,
            min_confidence=0.6,
            return_window_days=30,
        )
        refund_count = await session.scalar(
            select(func.count()).select_from(Refund).where(Refund.order_id == "ord_aarav_hoodie")
        )
    assert first["status"] == "completed"
    assert second["idempotent"] is True
    assert second["refund_id"] == first["refund_id"]
    assert refund_count == 1
    assert idempotency_key("run_once", "issue_refund", "ord_aarav_hoodie", 249900) == first["idempotency_key"]


@pytest.mark.asyncio
async def test_oversized_refund_does_not_write(seeded: None) -> None:
    proposal = {
        "action": "issue_refund",
        "order_id": "ord_aarav_hoodie",
        "amount_cents": 10_000_000,
        "confidence": 0.9,
        "policy_citations": ["policy:refunds"],
        "evidence_ids": ["order:ord_aarav_hoodie", "policy:refunds"],
    }
    async with session_scope("customer", "cust_aarav") as session:
        await _parent_run(session, "run_big")
        result = await apply_action(
            session,
            run_id="run_big",
            proposal=proposal,
            customer_id="cust_aarav",
            seen_evidence=set(proposal["evidence_ids"]),
            min_confidence=0.6,
            return_window_days=30,
        )
        refund_count = await session.scalar(
            select(func.count()).select_from(Refund).where(Refund.order_id == "ord_aarav_hoodie")
        )
    assert result["status"] == "blocked"
    assert "amount_exceeds_paid" in result["reasons"]
    assert refund_count == 0


@pytest.mark.asyncio
async def test_staff_can_read_every_order(seeded: None) -> None:
    async with session_scope("agent", "staff_agent") as session:
        count = await session.scalar(select(func.count()).select_from(Order))
    assert count == 19


@pytest.mark.asyncio
async def test_unset_actor_sees_nothing(seeded: None) -> None:
    from resolvedesk.db import get_sessionmaker

    factory = get_sessionmaker()
    async with factory() as session:
        async with session.begin():
            await session.execute(text("SELECT set_config('app.role', '', true)"))
            await session.execute(text("SELECT set_config('app.customer_id', '', true)"))
            count = await session.scalar(select(func.count()).select_from(Order))
    assert count == 0
