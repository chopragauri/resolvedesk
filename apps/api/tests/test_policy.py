"""Policy rule tests. These do not call a model."""

from __future__ import annotations

from datetime import timedelta

import pytest

from resolvedesk.clock import now
from resolvedesk.config import get_settings
from resolvedesk.policies import load_policy_files
from resolvedesk.policy import (
    RETURN_WINDOW_DAYS,
    OrderFacts,
    evaluate_gate,
    within_return_window,
)


def _facts(**overrides: object) -> OrderFacts:
    base = dict(
        id="ord_test",
        customer_id="cust_test",
        status="delivered",
        delivered_at=now() - timedelta(days=5),
        shipment_status="delivered",
        eta_at=None,
        paid_cents=100000,
        refunded_cents=0,
        has_replacement=False,
    )
    base.update(overrides)
    return OrderFacts(**base)  # type: ignore[arg-type]


def _proposal(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "action": "issue_refund",
        "amount_cents": 100000,
        "order_id": "ord_test",
        "confidence": 0.9,
        "policy_citations": ["policy:returns"],
        "evidence_ids": ["order:ord_test", "policy:returns"],
    }
    base.update(overrides)
    return base


SEEN = {
    "order:ord_test",
    "policy:returns",
    "policy:refunds",
    "policy:cancellation",
    "policy:delivery",
}


def gate(proposal: dict[str, object], order: OrderFacts | None = None) -> list[str]:
    decision = evaluate_gate(
        proposal,
        _facts() if order is None else order,
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    return decision.reasons


def test_return_window_constant_matches_documents_and_settings() -> None:
    assert RETURN_WINDOW_DAYS == 30
    assert get_settings().return_window_days == RETURN_WINDOW_DAYS
    text = "\n".join(body for _, _, body in load_policy_files())
    assert "30 days" in text
    assert "2 days" in text


def test_window_edges() -> None:
    assert within_return_window(now() - timedelta(days=30), now())
    assert not within_return_window(now() - timedelta(days=31), now())
    assert not within_return_window(None, now())


def test_refund_inside_window_is_allowed() -> None:
    decision = evaluate_gate(
        _proposal(),
        _facts(),
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    assert decision.ok


def test_refund_outside_window_is_denied() -> None:
    assert gate(_proposal(), _facts(delivered_at=now() - timedelta(days=45))) == ["return_window_closed"]


def test_oversized_refund_is_denied() -> None:
    assert "amount_exceeds_paid" in gate(_proposal(amount_cents=100001))


def test_full_second_refund_is_denied() -> None:
    assert gate(_proposal(), _facts(refunded_cents=100000, status="refunded")) == ["already_fully_refunded"]


@pytest.mark.parametrize(
    ("owner", "reason"),
    [("cust_other", "order_not_owned")],
)
def test_other_customers_order_is_denied(owner: str, reason: str) -> None:
    assert gate(_proposal(), _facts(customer_id=owner)) == [reason]


def test_missing_order_is_denied() -> None:
    decision = evaluate_gate(
        _proposal(),
        None,
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    assert decision.reasons == ["order_not_found"]


def test_unseen_citation_escalates() -> None:
    assert "evidence_not_seen" in gate(_proposal(policy_citations=["policy:forged"]))


def test_low_confidence_escalates() -> None:
    assert gate(_proposal(confidence=0.2)) == ["low_confidence"]


def test_refund_requires_delivered_status() -> None:
    assert gate(_proposal(), _facts(status="paid", shipment_status="pending", delivered_at=None)) == [
        "status_not_allowed"
    ]


def test_partial_refund_within_remaining_is_allowed() -> None:
    decision = evaluate_gate(
        _proposal(amount_cents=20000),
        _facts(refunded_cents=30000),
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    assert decision.ok


def test_cancel_unshipped_refunds_remaining() -> None:
    decision = evaluate_gate(
        _proposal(action="cancel_order", amount_cents=100000, policy_citations=["policy:cancellation"]),
        _facts(status="paid", shipment_status="pending", delivered_at=None),
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    assert decision.ok


def test_cancel_delivered_is_denied() -> None:
    assert "status_not_allowed" in gate(_proposal(action="cancel_order"))


def test_late_shipment_can_be_cancelled() -> None:
    decision = evaluate_gate(
        _proposal(action="cancel_order", policy_citations=["policy:cancellation"]),
        _facts(
            status="shipped",
            shipment_status="shipped",
            delivered_at=None,
            eta_at=now() - timedelta(days=4),
        ),
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    assert decision.ok


def test_on_time_shipment_cannot_be_cancelled() -> None:
    assert "status_not_allowed" in gate(
        _proposal(action="cancel_order"),
        _facts(
            status="shipped",
            shipment_status="shipped",
            delivered_at=None,
            eta_at=now() + timedelta(days=2),
        ),
    )


def test_replacement_inside_window() -> None:
    decision = evaluate_gate(
        _proposal(action="create_replacement", amount_cents=None, policy_citations=["policy:returns"]),
        _facts(),
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    assert decision.ok


def test_duplicate_replacement_is_denied() -> None:
    assert "duplicate_replacement" in gate(
        _proposal(action="create_replacement", amount_cents=None),
        _facts(has_replacement=True),
    )


def test_address_change_before_shipment() -> None:
    decision = evaluate_gate(
        _proposal(
            action="update_address",
            amount_cents=None,
            new_address="221B Baker Street, Bengaluru",
            policy_citations=["policy:delivery"],
        ),
        _facts(status="paid", shipment_status="pending", delivered_at=None),
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    assert decision.ok


def test_address_change_after_shipment_is_denied() -> None:
    assert "status_not_allowed" in gate(
        _proposal(action="update_address", amount_cents=None, new_address="221B Baker Street, Bengaluru"),
        _facts(status="shipped", shipment_status="shipped"),
    )


def test_reply_only_does_not_require_an_order() -> None:
    decision = evaluate_gate(
        _proposal(
            action="reply_only",
            amount_cents=None,
            policy_citations=[],
            evidence_ids=["policy:delivery"],
        ),
        None,
        customer_id="cust_test",
        seen_evidence=SEEN,
        now=now(),
        min_confidence=0.6,
    )
    assert decision.ok
