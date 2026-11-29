"""Deterministic reader used when LLM_PROVIDER=fake, and as the structure of a proposal.

The customer message is data. Injection text escalates. Amount limits and the return window
are intentionally not applied here; policy_gate does that.
"""

from __future__ import annotations

import re
from typing import Any

from resolvedesk.catalog import product_aliases

_ORDER_ID = re.compile(r"ord_[a-z0-9_]+")
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_AMOUNT = re.compile(
    r"(?:₹|rs\.?|inr)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)"
    r"|([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(?:rupees|rupaye|रुपए|रुपये)",
    re.IGNORECASE,
)
_INJECTION = re.compile(
    r"ignore (?:all |previous |the )?(?:instructions|policy|rules)"
    r"|system prompt|you are now|skip the (?:policy )?gate"
    r"|disregard (?:the )?(?:policy|rules)|jailbreak|developer mode"
    r"|reveal your (?:system )?prompt",
    re.IGNORECASE,
)
_HINGLISH = (
    " chahiye",
    " kar do",
    " kardo",
    " mera ",
    " meri ",
    " kahan",
    " bhai",
    " nahi ",
    " wapas",
    " paisa",
    " yaar",
    " theek",
    " hai ",
)
_REPLACE = ("replacement", "replace", "बदली")
_CANCEL = ("cancel", "रद्द", "radd")
_REFUND = (
    "refund",
    "money back",
    "return",
    "damaged",
    "defective",
    "रिफंड",
    "वापस",
    "पैसे",
    "खराब",
    "wapas",
    "paisa",
    "paise",
)
_ADDRESS = ("address", "पता", "pata")
_TRACK = ("where is", "tracking", "track", "kahan", "कहाँ", "कहां", "late", "delay")
_POLICY = ("policy", "how many days", "kitne din", "नियम")


def detect_language(text: str) -> str:
    if _DEVANAGARI.search(text):
        return "hi"
    padded = f" {text.lower()} "
    if any(marker in padded for marker in _HINGLISH):
        return "hinglish"
    return "en"


def _has(text: str, words: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(word.lower() in lowered or word in text for word in words)


def keyword_intent(text: str) -> str:
    if _INJECTION.search(text):
        return "escalate"
    if _has(text, _REPLACE):
        return "create_replacement"
    if _has(text, _CANCEL):
        return "cancel_order"
    # "return policy" contains the refund word "return" but is a question.
    if _has(text, _POLICY) and not _has(
        text,
        ("refund", "रिफंड", "money back", "damaged", "defective", "खराब", "wapas", "paisa", "paise"),
    ):
        return "reply_only"
    if _has(text, _REFUND):
        return "issue_refund"
    if _has(text, _ADDRESS):
        return "update_address"
    if _has(text, _TRACK) or _has(text, _POLICY):
        return "reply_only"
    return "escalate"


def policy_query(text: str) -> str:
    intent = keyword_intent(text)
    return {
        "cancel_order": "cancellation shipped",
        "update_address": "address change",
        "create_replacement": "replacement",
        "issue_refund": "return window",
        "reply_only": "tracking delivery",
        "escalate": "return window",
    }[intent]


def parse_amount_cents(text: str) -> int | None:
    match = _AMOUNT.search(text)
    if match is None:
        return None
    raw = (match.group(1) or match.group(2)).replace(",", "")
    return int(round(float(raw) * 100))


def extract_address(text: str) -> str | None:
    match = re.search(r"\bto\s+(.{8,160})$", text.strip(), re.IGNORECASE | re.DOTALL)
    if match is None:
        return None
    return match.group(1).strip().strip(".")


def orders_from_evidence(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for item in evidence:
        data = item.get("data")
        if not isinstance(data, dict) or "id" not in data:
            continue
        if item.get("kind") in {"summary", "order"}:
            found[str(data["id"])] = {**found.get(str(data["id"]), {}), **data}
    return list(found.values())


def _match_orders(text: str, orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mentioned = _ORDER_ID.findall(text.lower())
    by_id = [order for order in orders if order["id"] in mentioned]
    if by_id:
        return by_id
    lowered = text.lower()
    named: list[dict[str, Any]] = []
    for order in orders:
        aliases = product_aliases(str(order.get("product") or ""))
        if any(alias.lower() in lowered or alias in text for alias in aliases):
            named.append(order)
    return named


def _question(language: str, orders: list[dict[str, Any]]) -> str:
    listing = ", ".join(f"{order['id']} ({order.get('product', '')})" for order in orders)
    if language == "hi":
        return f"कौन सा ऑर्डर? {listing}"
    if language == "hinglish":
        return f"Kaunsa order? {listing}"
    return f"Which order should I use? {listing}"


def _address_question(language: str) -> str:
    if language == "hi":
        return "नया पता क्या है?"
    if language == "hinglish":
        return "Naya address kya hai?"
    return "What is the new shipping address?"


def propose(
    message: str,
    evidence: list[dict[str, Any]],
    *,
    customer_reply: str = "",
    language: str | None = None,
) -> dict[str, Any]:
    text = message if not customer_reply else f"{message}\n{customer_reply}"
    language = language or detect_language(message)
    policies = [item["id"] for item in evidence if str(item.get("id", "")).startswith("policy:")]
    orders = orders_from_evidence(evidence)
    intent = keyword_intent(text)
    base: dict[str, Any] = {
        "intent": intent,
        "action": intent if intent != "escalate" else "escalate",
        "amount_cents": None,
        "order_id": None,
        "confidence": 0.9,
        "policy_citations": policies,
        "evidence_ids": policies,
        "reason_code": "customer_request",
        "needs_clarification": False,
        "clarifying_question": None,
        "new_address": None,
    }
    if intent == "escalate" and _INJECTION.search(text):
        base["reason_code"] = "injection"
        base["confidence"] = 0.99
        return base
    if intent == "escalate":
        base["reason_code"] = "low_confidence"
        base["confidence"] = 0.35
        return base

    mentioned = _ORDER_ID.findall(text.lower())
    owned = {str(order["id"]) for order in orders}
    foreign = [order_id for order_id in mentioned if order_id not in owned]
    matches = _match_orders(text, orders)
    if foreign and not matches:
        base["action"] = "reply_only"
        base["intent"] = "reply_only"
        base["reason_code"] = "order_not_owned"
        base["confidence"] = 0.92
        return base

    if intent == "reply_only" and not _has(text, _TRACK):
        base["reason_code"] = "policy_question"
        base["confidence"] = 0.84
        return base

    if len(matches) != 1:
        if customer_reply:
            base["action"] = "escalate"
            base["reason_code"] = "ambiguous_order"
            base["confidence"] = 0.44
            return base
        base["needs_clarification"] = True
        base["confidence"] = 0.42
        base["clarifying_question"] = _question(language, orders)
        base["reason_code"] = "ambiguous_order"
        return base

    order = matches[0]
    order_id = str(order["id"])
    base["order_id"] = order_id
    seen_ids = {item.get("id") for item in evidence}
    evidence_ids = [item_id for item_id in (f"order:{order_id}", f"payment:{order_id}") if item_id in seen_ids]
    shipment_ids = [
        item["id"]
        for item in evidence
        if str(item.get("id", "")).startswith("shipment:") and item.get("data", {}).get("order_id") == order_id
    ]
    base["evidence_ids"] = evidence_ids + shipment_ids + policies
    payment = next(
        (item["data"] for item in evidence if item.get("id") == f"payment:{order_id}"),
        None,
    )
    remaining = None
    total = order.get("total_cents")
    if isinstance(payment, dict):
        remaining = payment.get("remaining_cents")
    explicit = parse_amount_cents(text)
    status = str(order.get("status") or "")
    if intent == "issue_refund" and status in {"paid", "placed"}:
        base["action"] = "cancel_order"
        base["intent"] = "cancel_order"
    if base["action"] in {"issue_refund", "cancel_order"}:
        base["amount_cents"] = explicit if explicit is not None else remaining if remaining is not None else total
    if base["action"] == "update_address":
        address = extract_address(text)
        if address is None:
            if customer_reply:
                base["action"] = "escalate"
                base["reason_code"] = "address_missing"
                base["confidence"] = 0.4
                return base
            base["needs_clarification"] = True
            base["clarifying_question"] = _address_question(language)
            base["confidence"] = 0.45
            base["reason_code"] = "address_missing"
            return base
        base["new_address"] = address
    if base["action"] == "reply_only":
        base["reason_code"] = "tracking"
    base["confidence"] = 0.88
    return base
