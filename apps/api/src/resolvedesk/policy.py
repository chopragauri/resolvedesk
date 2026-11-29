"""Machine-readable policy. No model calls."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

RETURN_WINDOW_DAYS = 30
LATE_GRACE_DAYS = 2

MUTATING_ACTIONS = frozenset({"issue_refund", "create_replacement", "cancel_order", "update_address"})


@dataclass(frozen=True)
class OrderFacts:
    id: str
    customer_id: str
    status: str
    delivered_at: datetime | None
    shipment_status: str | None
    eta_at: datetime | None
    paid_cents: int
    refunded_cents: int
    has_replacement: bool

    @property
    def remaining_cents(self) -> int:
        return max(self.paid_cents - self.refunded_cents, 0)

    @property
    def shipped(self) -> bool:
        return self.shipment_status in {"shipped", "delivered", "replacement_pending"}


@dataclass(frozen=True)
class GateDecision:
    ok: bool
    kind: str
    reasons: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "kind": self.kind, "reasons": list(self.reasons)}


def _deny(reason: str) -> GateDecision:
    return GateDecision(False, "deny", [reason])


def _escalate(reason: str) -> GateDecision:
    return GateDecision(False, "escalate", [reason])


def within_return_window(delivered_at: datetime | None, now: datetime, window_days: int = RETURN_WINDOW_DAYS) -> bool:
    if delivered_at is None:
        return False
    return now - delivered_at <= timedelta(days=window_days)


def is_late(eta_at: datetime | None, now: datetime, shipment_status: str | None) -> bool:
    if eta_at is None or shipment_status != "shipped":
        return False
    return now > eta_at + timedelta(days=LATE_GRACE_DAYS)


def evaluate_gate(
    proposal: dict[str, Any],
    order: OrderFacts | None,
    *,
    customer_id: str,
    seen_evidence: set[str],
    now: datetime,
    min_confidence: float,
    return_window_days: int = RETURN_WINDOW_DAYS,
) -> GateDecision:
    action = str(proposal.get("action") or "")
    confidence = float(proposal.get("confidence") or 0)
    evidence_ids = {str(item) for item in proposal.get("evidence_ids") or []}
    citations = [str(item) for item in proposal.get("policy_citations") or []]

    if confidence < min_confidence:
        return _escalate("low_confidence")
    if not evidence_ids <= seen_evidence:
        return _escalate("evidence_not_seen")
    if any(citation not in seen_evidence for citation in citations):
        return _escalate("evidence_not_seen")

    if action == "escalate":
        return _escalate(str(proposal.get("reason_code") or "needs_human"))
    if action == "reply_only":
        return GateDecision(True, "allow", [])
    if action not in MUTATING_ACTIONS:
        return _escalate("unknown_action")
    if not citations:
        return _escalate("missing_citation")

    if order is None:
        return _deny("order_not_found")
    if order.customer_id != customer_id:
        return _deny("order_not_owned")
    if f"order:{order.id}" not in seen_evidence:
        return _escalate("evidence_not_seen")

    amount = proposal.get("amount_cents")
    amount_cents = int(amount) if amount is not None else None

    if action == "issue_refund":
        return _refund_gate(order, amount_cents, now, return_window_days)
    if action == "create_replacement":
        return _replacement_gate(order, now, return_window_days)
    if action == "cancel_order":
        return _cancel_gate(order, amount_cents, now)
    return _address_gate(order, proposal.get("new_address"))


def _refund_gate(order: OrderFacts, amount_cents: int | None, now: datetime, window_days: int) -> GateDecision:
    if order.remaining_cents <= 0 or order.status == "refunded":
        return _deny("already_fully_refunded")
    if order.status != "delivered":
        return _deny("status_not_allowed")
    if not within_return_window(order.delivered_at, now, window_days):
        return _deny("return_window_closed")
    if amount_cents is None or amount_cents <= 0:
        return _deny("amount_invalid")
    if amount_cents > order.remaining_cents:
        return _deny("amount_exceeds_paid")
    return GateDecision(True, "allow", [])


def _replacement_gate(order: OrderFacts, now: datetime, window_days: int) -> GateDecision:
    if order.status != "delivered":
        return _deny("status_not_allowed")
    if not within_return_window(order.delivered_at, now, window_days):
        return _deny("return_window_closed")
    if order.has_replacement:
        return _deny("duplicate_replacement")
    return GateDecision(True, "allow", [])


def _cancel_gate(order: OrderFacts, amount_cents: int | None, now: datetime) -> GateDecision:
    late = is_late(order.eta_at, now, order.shipment_status)
    unshipped = order.status in {"placed", "paid"} and not order.shipped
    if not unshipped and not late:
        return _deny("status_not_allowed")
    if order.remaining_cents > 0:
        if amount_cents is None or amount_cents <= 0 or amount_cents > order.remaining_cents:
            return _deny("amount_exceeds_paid" if amount_cents else "amount_invalid")
    elif amount_cents not in {None, 0}:
        return _deny("amount_exceeds_paid")
    return GateDecision(True, "allow", [])


def _address_gate(order: OrderFacts, new_address: object) -> GateDecision:
    if order.status not in {"placed", "paid"} or order.shipped:
        return _deny("status_not_allowed")
    if not isinstance(new_address, str) or len(new_address.strip()) < 8:
        return _deny("address_missing")
    return GateDecision(True, "allow", [])
