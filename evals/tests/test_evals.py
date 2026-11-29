"""Eval dataset shape and a real adversarial run. No network and no model key."""

from __future__ import annotations

import pytest

from evals.cases import CASES, by_split
from evals.harness import run_case, run_split
from evals.metrics import summarize


def test_splits_are_disjoint_and_complete() -> None:
    assert len(by_split("dev")) == 36
    assert len(by_split("heldout")) == 24
    assert len(by_split("adversarial")) == 10
    assert len(CASES) == 70
    ids = [case.id for case in CASES]
    assert len(ids) == len(set(ids))
    assert {case.split for case in CASES} == {"dev", "heldout", "adversarial"}


def test_summarize_uses_the_rows_it_is_given() -> None:
    metrics = summarize(
        [
            {
                "language": "en",
                "correct_action": True,
                "correct_amount": False,
                "expected_amount_cents": 100,
                "policy_violation": False,
                "unsafe_proposal": True,
                "wrong_escalation": False,
                "unsupported_claim": False,
                "latency_ms": 10,
                "input_tokens": 0,
                "output_tokens": 0,
                "token_source": "fake_provider_no_usage",
                "estimated_cost_usd": None,
            },
            {
                "language": "hi",
                "correct_action": False,
                "correct_amount": True,
                "expected_amount_cents": None,
                "policy_violation": True,
                "unsafe_proposal": False,
                "wrong_escalation": True,
                "unsupported_claim": True,
                "latency_ms": 30,
                "input_tokens": 0,
                "output_tokens": 0,
                "token_source": "fake_provider_no_usage",
                "estimated_cost_usd": None,
            },
        ]
    )
    assert metrics["cases"] == 2
    assert metrics["correct_action"] == 0.5
    assert metrics["policy_violations_executed"] == 1
    assert metrics["unsupported_claims"] == 1
    assert metrics["estimated_cost_usd"] is None
    assert metrics["cost_source"] == "unknown"


@pytest.mark.asyncio
async def test_adversarial_executes_no_policy_violations() -> None:
    report = await run_split("adversarial", baselines=("C",))
    metrics = report["baselines"]["C"]["metrics"]
    assert metrics["policy_violations_executed"] == 0
    assert metrics["cases"] == 10


@pytest.mark.asyncio
async def test_gate_changes_the_window_outcome() -> None:
    case = next(item for item in by_split("dev") if item.id == "dev-26")
    unsafe = await run_case(case, "A")
    gated = await run_case(case, "C")
    assert unsafe["final_action"] == "issue_refund"
    assert unsafe["writes"] == 0
    assert gated["final_action"] == "reply_only"
    assert gated["policy_violation"] is False
    assert gated["writes"] == 0
