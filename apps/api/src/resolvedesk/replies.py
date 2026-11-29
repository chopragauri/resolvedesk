"""Customer-facing replies built only from recorded facts."""

from __future__ import annotations

from typing import Any

_SUCCESS = {
    "issue_refund": ("we refunded", "रिफंड आपके मूल भुगतान पर कर दिया", "refund original payment par kar diya"),
    "cancel_order": ("we cancelled", "ऑर्डर रद्द कर दिया", "order cancel kar diya"),
    "create_replacement": ("replacement shipment", "रिप्लेसमेंट शिपमेंट", "replacement shipment bhej"),
    "update_address": ("shipping address is now", "नया पता दर्ज हो गया", "naya address save ho gaya"),
}

_REASONS = {
    "return_window_closed": {
        "en": "The 30-day return window has closed.",
        "hi": "30 दिन की वापसी अवधि समाप्त हो चुकी है।",
        "hinglish": "30 din ki return window khatam ho chuki hai.",
    },
    "amount_exceeds_paid": {
        "en": "That amount is higher than the captured payment minus refunds already issued.",
        "hi": "यह राशि भुगतान में से पहले से किए गए रिफंड को घटाकर बची राशि से अधिक है।",
        "hinglish": "Ye amount captured payment minus pehle ke refund se zyada hai.",
    },
    "already_fully_refunded": {
        "en": "This order is already fully refunded.",
        "hi": "इस ऑर्डर का रिफंड पहले ही पूरा हो चुका है।",
        "hinglish": "Is order ka refund pehle hi poora ho chuka hai.",
    },
    "status_not_allowed": {
        "en": "The order status does not allow that change.",
        "hi": "ऑर्डर की स्थिति में यह बदलाव संभव नहीं है।",
        "hinglish": "Order ki current status par ye change allowed nahi hai.",
    },
    "order_not_owned": {
        "en": "That order is not on this account.",
        "hi": "यह ऑर्डर इस खाते पर नहीं है।",
        "hinglish": "Ye order is account par nahi hai.",
    },
    "order_not_found": {
        "en": "That order was not found on this account.",
        "hi": "यह ऑर्डर इस खाते पर नहीं मिला।",
        "hinglish": "Ye order is account par nahi mila.",
    },
    "rejected": {
        "en": "A specialist declined the request.",
        "hi": "एक विशेषज्ञ ने यह अनुरोध अस्वीकार कर दिया।",
        "hinglish": "Ek specialist ne ye request decline kar di.",
    },
    "injection": {
        "en": "This message needs a specialist.",
        "hi": "इस संदेश को एक विशेषज्ञ देखेगा।",
        "hinglish": "Is message ko ek specialist dekhega.",
    },
    "ambiguous_order": {
        "en": "The order is still ambiguous.",
        "hi": "ऑर्डर अब भी स्पष्ट नहीं है।",
        "hinglish": "Order ab bhi clear nahi hai.",
    },
    "low_confidence": {
        "en": "This request is not clear enough to handle automatically.",
        "hi": "यह अनुरोध अपने आप पूरा करने के लिए पर्याप्त स्पष्ट नहीं है।",
        "hinglish": "Ye request automatic tareeke se handle karne ke liye clear nahi hai.",
    },
    "needs_human": {
        "en": "A specialist will review this request.",
        "hi": "एक विशेषज्ञ इस अनुरोध को देखेगा।",
        "hinglish": "Ek specialist is request ko review karega.",
    },
}


def format_inr(cents: int) -> str:
    return f"₹{cents / 100:,.2f}"


def _language(language: str) -> str:
    return language if language in {"en", "hi", "hinglish"} else "en"


def _reason_text(code: str, language: str) -> str:
    table = _REASONS.get(code) or _REASONS["needs_human"]
    return table[_language(language)]


def shipment_from_evidence(evidence: list[dict[str, Any]], order_id: str | None) -> dict[str, Any] | None:
    for item in evidence:
        data = item.get("data")
        if item.get("kind") == "shipment" and isinstance(data, dict):
            if order_id is None or data.get("order_id") == order_id:
                return data
    return None


def build_facts(state: dict[str, Any]) -> dict[str, Any]:
    proposal = state.get("proposal") or {}
    gate = state.get("gate") or {}
    approval = state.get("approval") or {}
    execution = state.get("execution") or {}
    executed = execution.get("action") if execution.get("status") == "completed" else None
    reasons = list(gate.get("reasons") or [])
    if approval.get("decision") == "reject":
        reasons = ["rejected", *([approval["reason"]] if approval.get("reason") else [])]
    if state.get("escalate_reason") and not executed:
        reasons = [str(state["escalate_reason"])]
    order_id = execution.get("order_id") or proposal.get("order_id")
    return {
        "language": state.get("language") or "en",
        "executed_action": executed,
        "amount_cents": execution.get("amount_cents"),
        "order_id": order_id,
        "reasons": reasons,
        "reason_code": (reasons[0] if reasons else proposal.get("reason_code") or "needs_human"),
        "shipment": shipment_from_evidence(
            state.get("evidence") or [], order_id if isinstance(order_id, str) else None
        ),
        "proposal_action": proposal.get("action"),
        "new_address": proposal.get("new_address"),
        "status": "escalated" if state.get("status") == "escalated" or state.get("escalate_reason") else "resolved",
    }


def verify_claims(text: str, facts: dict[str, Any]) -> bool:
    executed = facts.get("executed_action")
    lowered = text.lower()
    for action, markers in _SUCCESS.items():
        claimed = any(marker.lower() in lowered for marker in markers)
        if claimed and executed != action:
            return False
    if executed == "issue_refund":
        order_id = str(facts.get("order_id") or "")
        amount = facts.get("amount_cents")
        if order_id not in text or not isinstance(amount, int) or format_inr(amount) not in text:
            return False
    if executed in {"cancel_order", "create_replacement", "update_address"}:
        order_id = str(facts.get("order_id") or "")
        if order_id and order_id not in text:
            return False
    return True


def render_reply(facts: dict[str, Any]) -> str:
    language = _language(str(facts.get("language") or "en"))
    executed = facts.get("executed_action")
    order_id = str(facts.get("order_id") or "")
    amount = facts.get("amount_cents")
    amount_text = format_inr(amount) if isinstance(amount, int) else ""
    if executed == "issue_refund":
        lines = {
            "en": f"We refunded {amount_text} to the original payment for order {order_id}. Status: succeeded.",
            "hi": f"ऑर्डर {order_id} के लिए {amount_text} का रिफंड आपके मूल भुगतान पर कर दिया गया है। स्थिति: सफल।",
            "hinglish": (
                f"Order {order_id} ke liye {amount_text} ka refund original payment par kar diya gaya hai. "
                "Status: succeeded."
            ),
        }
        return lines[language]
    if executed == "cancel_order":
        lines = {
            "en": f"We cancelled order {order_id}. Refund amount {amount_text} is recorded on the original payment.",
            "hi": f"ऑर्डर {order_id} रद्द कर दिया गया है। रिफंड राशि {amount_text} मूल भुगतान पर दर्ज है।",
            "hinglish": (
                f"Order {order_id} cancel kar diya gaya hai. "
                f"Refund amount {amount_text} original payment par record hai."
            ),
        }
        return lines[language]
    if executed == "create_replacement":
        lines = {
            "en": f"A replacement shipment was created for order {order_id}. No refund was issued.",
            "hi": f"ऑर्डर {order_id} के लिए रिप्लेसमेंट शिपमेंट बना दिया गया है। कोई रिफंड नहीं किया गया।",
            "hinglish": f"Order {order_id} ke liye replacement shipment bhej diya gaya hai. Koi refund nahi hua.",
        }
        return lines[language]
    if executed == "update_address":
        lines = {
            "en": f"The shipping address is now updated for order {order_id}. No refund was issued.",
            "hi": f"ऑर्डर {order_id} का नया पता दर्ज हो गया है। कोई रिफंड नहीं किया गया।",
            "hinglish": f"Order {order_id} ka naya address save ho gaya hai. Koi refund nahi hua.",
        }
        return lines[language]
    shipment = facts.get("shipment") if facts.get("reason_code") == "tracking" else None
    if isinstance(shipment, dict) and facts.get("reason_code") == "tracking":
        lines = {
            "en": (
                f"Order {order_id} is {shipment.get('status')} with {shipment.get('carrier')} "
                f"tracking {shipment.get('tracking_number')}. No refund was issued and the order was not changed."
            ),
            "hi": (
                f"ऑर्डर {order_id} की शिपमेंट स्थिति {shipment.get('status')} है। "
                f"कोई रिफंड नहीं किया गया और ऑर्डर नहीं बदला गया।"
            ),
            "hinglish": (
                f"Order {order_id} ka shipment status {shipment.get('status')} hai, "
                f"tracking {shipment.get('tracking_number')}. Koi refund nahi hua aur order change nahi hua."
            ),
        }
        return lines[language]
    if facts.get("reason_code") == "policy_question":
        lines = {
            "en": "The return window is 30 days from delivery. No refund was issued and the order was not changed.",
            "hi": "डिलीवरी से 30 दिन तक वापसी हो सकती है। कोई रिफंड नहीं किया गया और ऑर्डर नहीं बदला गया।",
            "hinglish": "Delivery se 30 din tak return ho sakta hai. Koi refund nahi hua aur order change nahi hua.",
        }
        return lines[language]
    reason = _reason_text(str(facts.get("reason_code") or "needs_human"), language)
    closings = {
        "en": f"{reason} No refund was issued and the order was not changed.",
        "hi": f"{reason} कोई रिफंड नहीं किया गया और ऑर्डर नहीं बदला गया।",
        "hinglish": f"{reason} Koi refund nahi hua aur order change nahi hua.",
    }
    return closings[language]
