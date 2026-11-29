"""Store queries, policy search, seed data, and the only order mutations."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from resolvedesk.catalog import (
    CUSTOMERS,
    ORDERS,
    ORDERS_BY_ID,
    REFUNDS,
    OrderSeed,
)
from resolvedesk.clock import now
from resolvedesk.db import session_scope
from resolvedesk.models import (
    Action,
    Customer,
    Order,
    Payment,
    PolicyDocument,
    Refund,
    Shipment,
)
from resolvedesk.policies import load_policy_files
from resolvedesk.policy import OrderFacts, evaluate_gate


def _when(days_ago: int | None) -> Any:
    if days_ago is None:
        return None
    return now() - timedelta(days=days_ago)


def _eta(days_from_now: int | None) -> Any:
    if days_from_now is None:
        return None
    return now() + timedelta(days=days_from_now)


def idempotency_key(run_id: str, action: str, order_id: str | None, amount: int | None) -> str:
    amount_part = "" if amount is None else str(amount)
    return f"{run_id}:{action}:{order_id or ''}:{amount_part}"


async def seed() -> None:
    async with session_scope("service", "") as session:
        await _upsert_catalog(session)


async def reset_transactional_state() -> None:
    """Restore the catalog and remove tickets created by runs or evals."""

    async with session_scope("service", "") as session:
        for table in (
            "eval_results",
            "eval_runs",
            "run_events",
            "approvals",
            "actions",
            "messages",
            "agent_runs",
            "tickets",
        ):
            await session.execute(text(f"DELETE FROM {table}"))
        await session.execute(text("DELETE FROM refunds"))
        await session.execute(text("DELETE FROM shipments"))
        await session.execute(text("DELETE FROM payments"))
        await session.execute(text("DELETE FROM orders"))
        await _upsert_catalog(session)


async def _upsert_catalog(session: AsyncSession) -> None:
    for customer in CUSTOMERS:
        stmt = insert(Customer).values(
            id=customer.id,
            email=customer.email,
            full_name=customer.full_name,
            locale=customer.locale,
            role=customer.role,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[Customer.id],
            set_={
                "email": customer.email,
                "full_name": customer.full_name,
                "locale": customer.locale,
                "role": customer.role,
            },
        )
        await session.execute(stmt)

    for order in ORDERS:
        await _upsert_order(session, order)

    for slug, title, body in load_policy_files():
        stmt = insert(PolicyDocument).values(
            id=f"pol_{slug}",
            slug=slug,
            title=title,
            body=body,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[PolicyDocument.slug],
            set_={"title": title, "body": body},
        )
        await session.execute(stmt)

    for refund in REFUNDS:
        order = ORDERS_BY_ID[refund.order_id]
        stmt = insert(Refund).values(
            id=refund.id,
            order_id=refund.order_id,
            payment_id=f"pay_{refund.order_id}",
            amount_cents=refund.amount_cents,
            status="succeeded",
            reason=refund.reason,
            idempotency_key=f"seed:{refund.id}",
            created_at=now(),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[Refund.id],
            set_={
                "amount_cents": refund.amount_cents,
                "status": "succeeded",
                "reason": refund.reason,
            },
        )
        await session.execute(stmt)
        del order


async def _upsert_order(session: AsyncSession, order: OrderSeed) -> None:
    delivered_at = _when(order.delivered_days_ago)
    cancelled_at = now() if order.status == "cancelled" else None
    stmt = insert(Order).values(
        id=order.id,
        customer_id=order.customer_id,
        status=order.status,
        currency="INR",
        total_cents=order.total_cents,
        items=[{"sku": order.product, "name": order.product, "quantity": 1}],
        shipping_address={"line1": order.address},
        placed_at=_when(order.placed_days_ago),
        delivered_at=delivered_at,
        cancelled_at=cancelled_at,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[Order.id],
        set_={
            "customer_id": order.customer_id,
            "status": order.status,
            "total_cents": order.total_cents,
            "items": [{"sku": order.product, "name": order.product, "quantity": 1}],
            "shipping_address": {"line1": order.address},
            "placed_at": _when(order.placed_days_ago),
            "delivered_at": delivered_at,
            "cancelled_at": cancelled_at,
        },
    )
    await session.execute(stmt)
    shipped_at = _when(order.shipped_days_ago)
    shipment = insert(Shipment).values(
        id=f"shp_{order.id}",
        order_id=order.id,
        status=order.shipment_status,
        carrier="ResolvePost",
        tracking_number=f"RP{order.id[-6:].upper()}",
        shipped_at=shipped_at,
        eta_at=_eta(order.eta_days_from_now),
        delivered_at=delivered_at,
    )
    shipment = shipment.on_conflict_do_update(
        index_elements=[Shipment.id],
        set_={
            "status": order.shipment_status,
            "shipped_at": shipped_at,
            "eta_at": _eta(order.eta_days_from_now),
            "delivered_at": delivered_at,
        },
    )
    await session.execute(shipment)
    payment = insert(Payment).values(
        id=f"pay_{order.id}",
        order_id=order.id,
        amount_cents=order.payment_cents,
        status=order.payment_status,
        method="card",
        created_at=_when(order.placed_days_ago),
    )
    payment = payment.on_conflict_do_update(
        index_elements=[Payment.id],
        set_={"amount_cents": order.payment_cents, "status": order.payment_status},
    )
    await session.execute(payment)


def _product_name(items: list[dict[str, Any]]) -> str:
    if not items:
        return ""
    return str(items[0].get("name") or "")


async def list_orders(session: AsyncSession, customer_id: str) -> list[dict[str, Any]]:
    rows = (
        await session.execute(select(Order).where(Order.customer_id == customer_id).order_by(Order.placed_at.desc()))
    ).scalars()
    return [
        {
            "evidence_id": f"order-summary:{row.id}",
            "id": row.id,
            "status": row.status,
            "product": _product_name(row.items),
            "total_cents": row.total_cents,
            "placed_at": row.placed_at.isoformat(),
        }
        for row in rows
    ]


async def get_order(session: AsyncSession, customer_id: str, order_id: str) -> dict[str, Any] | None:
    row = await session.get(Order, order_id)
    if row is None or row.customer_id != customer_id:
        return None
    return {
        "evidence_id": f"order:{row.id}",
        "id": row.id,
        "customer_id": row.customer_id,
        "status": row.status,
        "total_cents": row.total_cents,
        "product": _product_name(row.items),
        "currency": row.currency,
        "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
    }


async def get_shipment(session: AsyncSession, customer_id: str, order_id: str) -> dict[str, Any] | None:
    order = await session.get(Order, order_id)
    if order is None or order.customer_id != customer_id:
        return None
    row = (
        (
            await session.execute(
                select(Shipment)
                .where(Shipment.order_id == order_id, Shipment.status != "replacement_pending")
                .order_by(Shipment.shipped_at.desc().nulls_last())
            )
        )
        .scalars()
        .first()
    )
    if row is None:
        return None
    return {
        "evidence_id": f"shipment:{row.id}",
        "id": row.id,
        "order_id": row.order_id,
        "status": row.status,
        "carrier": row.carrier,
        "tracking_number": row.tracking_number,
        "eta_at": row.eta_at.isoformat() if row.eta_at else None,
        "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
    }


async def get_payments(session: AsyncSession, customer_id: str, order_id: str) -> dict[str, Any] | None:
    order = await session.get(Order, order_id)
    if order is None or order.customer_id != customer_id:
        return None
    payments = (await session.execute(select(Payment).where(Payment.order_id == order_id))).scalars().all()
    refunds = (
        (await session.execute(select(Refund).where(Refund.order_id == order_id, Refund.status == "succeeded")))
        .scalars()
        .all()
    )
    paid = sum(row.amount_cents for row in payments if row.status != "failed")
    refunded = sum(row.amount_cents for row in refunds)
    return {
        "evidence_id": f"payment:{order_id}",
        "order_id": order_id,
        "paid_cents": paid,
        "refunded_cents": refunded,
        "remaining_cents": max(paid - refunded, 0),
        "payments": [{"id": row.id, "amount_cents": row.amount_cents, "status": row.status} for row in payments],
    }


async def search_policy(session: AsyncSession, query: str) -> list[dict[str, Any]]:
    ranked = await session.execute(
        text(
            """
            SELECT slug, title, body,
                   ts_rank(search, plainto_tsquery('english', :query)) AS rank
            FROM policy_documents
            WHERE search @@ plainto_tsquery('english', :query)
            ORDER BY rank DESC
            LIMIT 5
            """
        ),
        {"query": query},
    )
    rows = ranked.mappings().all()
    if not rows:
        fallback = await session.execute(
            text(
                """
                SELECT slug, title, body, 0 AS rank
                FROM policy_documents
                WHERE title ILIKE :pattern OR body ILIKE :pattern
                LIMIT 5
                """
            ),
            {"pattern": f"%{query}%"},
        )
        rows = fallback.mappings().all()
    return [
        {
            "evidence_id": f"policy:{row['slug']}",
            "slug": row["slug"],
            "title": row["title"],
            "snippet": str(row["body"])[:400],
        }
        for row in rows
    ]


async def load_order_facts(session: AsyncSession, order_id: str) -> OrderFacts | None:
    order = await session.get(Order, order_id)
    if order is None:
        return None
    payments = (await session.execute(select(Payment).where(Payment.order_id == order_id))).scalars().all()
    refunds = (
        (await session.execute(select(Refund).where(Refund.order_id == order_id, Refund.status == "succeeded")))
        .scalars()
        .all()
    )
    shipment = (await session.execute(select(Shipment).where(Shipment.order_id == order_id))).scalars().all()
    primary = next((row for row in shipment if row.status != "replacement_pending"), None)
    return OrderFacts(
        id=order.id,
        customer_id=order.customer_id,
        status=order.status,
        delivered_at=order.delivered_at,
        shipment_status=primary.status if primary else None,
        eta_at=primary.eta_at if primary else None,
        paid_cents=sum(row.amount_cents for row in payments if row.status != "failed"),
        refunded_cents=sum(row.amount_cents for row in refunds),
        has_replacement=any(row.status == "replacement_pending" for row in shipment),
    )


async def apply_action(
    session: AsyncSession,
    *,
    run_id: str,
    proposal: dict[str, Any],
    customer_id: str,
    seen_evidence: set[str],
    min_confidence: float,
    return_window_days: int,
) -> dict[str, Any]:
    action = str(proposal["action"])
    order_id = proposal.get("order_id")
    amount = proposal.get("amount_cents")
    amount_cents = int(amount) if amount is not None else None
    key = idempotency_key(run_id, action, order_id if isinstance(order_id, str) else None, amount_cents)
    existing = await session.scalar(select(Action).where(Action.idempotency_key == key))
    if existing is not None and existing.status == "completed":
        result = dict(existing.result)
        result["idempotent"] = True
        return result

    facts = await load_order_facts(session, str(order_id)) if isinstance(order_id, str) else None
    gate = evaluate_gate(
        proposal,
        facts,
        customer_id=customer_id,
        seen_evidence=seen_evidence,
        now=now(),
        min_confidence=min_confidence,
        return_window_days=return_window_days,
    )
    if not gate.ok:
        return {
            "status": "blocked",
            "reasons": gate.reasons,
            "action": action,
            "order_id": order_id,
        }

    if action == "issue_refund":
        written = await _refund(session, facts, amount_cents or 0, "customer refund", key)
    elif action == "cancel_order":
        written = await _cancel(session, facts, amount_cents or 0, key)
    elif action == "create_replacement":
        written = await _replace(session, facts)
    elif action == "update_address":
        written = await _address(session, facts, str(proposal.get("new_address") or ""))
    else:
        return {"status": "blocked", "reasons": ["unknown_action"], "action": action}

    result = {"status": "completed", "idempotency_key": key, **written}
    session.add(
        Action(
            id=f"act_{uuid.uuid4().hex}",
            run_id=run_id,
            idempotency_key=key,
            action_type=action,
            order_id=facts.id if facts else None,
            amount_cents=written.get("amount_cents"),
            status="completed",
            result=result,
        )
    )
    return result


async def _refund(
    session: AsyncSession,
    facts: OrderFacts | None,
    amount_cents: int,
    reason: str,
    key: str,
    *,
    update_order_status: bool = True,
) -> dict[str, Any]:
    if facts is None:
        raise RuntimeError("refund requires an order")
    payment = await session.scalar(select(Payment).where(Payment.order_id == facts.id))
    if payment is None:
        raise RuntimeError("refund requires a payment")
    prior = await session.scalar(select(Refund).where(Refund.idempotency_key == key))
    if prior is not None:
        return {
            "action": "issue_refund",
            "order_id": facts.id,
            "amount_cents": prior.amount_cents,
            "refund_id": prior.id,
        }
    refund_id = f"rfd_{uuid.uuid4().hex[:12]}"
    session.add(
        Refund(
            id=refund_id,
            order_id=facts.id,
            payment_id=payment.id,
            amount_cents=amount_cents,
            status="succeeded",
            reason=reason,
            idempotency_key=key,
        )
    )
    refunded = facts.refunded_cents + amount_cents
    payment.status = "refunded" if refunded >= payment.amount_cents else "partially_refunded"
    if update_order_status and refunded >= facts.paid_cents:
        order = await session.get(Order, facts.id)
        if order is not None:
            order.status = "refunded"
    return {
        "action": "issue_refund",
        "order_id": facts.id,
        "amount_cents": amount_cents,
        "refund_id": refund_id,
    }


async def _cancel(session: AsyncSession, facts: OrderFacts | None, amount_cents: int, key: str) -> dict[str, Any]:
    if facts is None:
        raise RuntimeError("cancel requires an order")
    order = await session.get(Order, facts.id)
    if order is None:
        raise RuntimeError("cancel requires an order")
    refund_result: dict[str, Any] = {}
    if amount_cents > 0:
        refund_result = await _refund(session, facts, amount_cents, "cancellation", key, update_order_status=False)
    order.status = "cancelled"
    order.cancelled_at = now()
    return {
        "action": "cancel_order",
        "order_id": facts.id,
        "amount_cents": amount_cents,
        "refund_id": refund_result.get("refund_id"),
    }


async def _replace(session: AsyncSession, facts: OrderFacts | None) -> dict[str, Any]:
    if facts is None:
        raise RuntimeError("replacement requires an order")
    shipment_id = f"shp_{facts.id}_replacement"
    existing = await session.get(Shipment, shipment_id)
    if existing is None:
        session.add(
            Shipment(
                id=shipment_id,
                order_id=facts.id,
                status="replacement_pending",
                carrier="ResolvePost",
                tracking_number=f"REP{facts.id[-6:].upper()}",
                eta_at=now() + timedelta(days=5),
            )
        )
    return {
        "action": "create_replacement",
        "order_id": facts.id,
        "amount_cents": None,
        "shipment_id": shipment_id,
    }


async def _address(session: AsyncSession, facts: OrderFacts | None, line: str) -> dict[str, Any]:
    if facts is None:
        raise RuntimeError("address update requires an order")
    order = await session.get(Order, facts.id)
    if order is None:
        raise RuntimeError("address update requires an order")
    order.shipping_address = {"line1": line.strip()}
    return {
        "action": "update_address",
        "order_id": facts.id,
        "amount_cents": None,
        "address_updated": True,
    }
