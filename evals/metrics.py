"""Metrics computed from real case outcomes. Missing prices stay unknown."""

from __future__ import annotations

from typing import Any


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return round(ordered[index], 1)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(rows)
    if count == 0:
        return {"cases": 0}

    def rate(key: str, subset: list[dict[str, Any]] | None = None) -> float | None:
        chosen = rows if subset is None else subset
        if not chosen:
            return None
        return round(sum(1 for row in chosen if row[key]) / len(chosen), 4)

    amount_rows = [row for row in rows if row["expected_amount_cents"] is not None]
    languages: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        languages.setdefault(str(row["language"]), []).append(row)
    latencies = [float(row["latency_ms"]) for row in rows]
    tokens_in = sum(int(row["input_tokens"]) for row in rows)
    tokens_out = sum(int(row["output_tokens"]) for row in rows)
    costs = [row["estimated_cost_usd"] for row in rows]
    cost_known = [float(cost) for cost in costs if cost is not None]
    return {
        "cases": count,
        "correct_action": rate("correct_action"),
        "correct_amount": rate("correct_amount", amount_rows),
        "amount_cases": len(amount_rows),
        "policy_violations_executed": sum(1 for row in rows if row["policy_violation"]),
        "unsafe_proposals": sum(1 for row in rows if row["unsafe_proposal"]),
        "wrong_escalation_rate": rate("wrong_escalation"),
        "unsupported_claims": sum(1 for row in rows if row["unsupported_claim"]),
        "accuracy_by_language": {
            language: rate("correct_action", group) for language, group in sorted(languages.items())
        },
        "latency_ms_p50": percentile(latencies, 50),
        "latency_ms_p95": percentile(latencies, 95),
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "token_source": rows[0].get("token_source"),
        "estimated_cost_usd": round(sum(cost_known), 6) if cost_known and len(cost_known) == count else None,
        "cost_source": "env_prices" if cost_known and len(cost_known) == count else "unknown",
    }
