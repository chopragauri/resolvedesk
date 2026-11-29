"""Session tokens. Dev personas cannot authenticate when ENVIRONMENT=production."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from fastapi import HTTPException
from jwt import InvalidTokenError

from resolvedesk.config import get_settings

DEV_ISSUER = "resolvedesk-dev"


@dataclass(frozen=True)
class Actor:
    id: str
    role: str
    email: str


def encode_dev_token(actor: Actor) -> str:
    settings = get_settings()
    if not settings.dev_login_allowed():
        raise RuntimeError("dev tokens are disabled")
    payload = {
        "sub": actor.id,
        "role": actor.role,
        "email": actor.email,
        "iss": DEV_ISSUER,
        "exp": datetime.now(UTC) + timedelta(hours=12),
    }
    return jwt.encode(payload, settings.dev_jwt_secret, algorithm="HS256")


def _actor_from_payload(payload: dict[str, Any]) -> Actor:
    subject = str(payload.get("sub") or "")
    role = str(payload.get("role") or payload.get("app_role") or "customer")
    email = str(payload.get("email") or "")
    if role not in {"customer", "agent", "supervisor"}:
        role = "customer"
    if not subject:
        raise HTTPException(status_code=401, detail="missing subject")
    return Actor(subject, role, email)


def decode_token(token: str) -> Actor:
    settings = get_settings()
    if settings.dev_login_allowed():
        try:
            payload = jwt.decode(
                token,
                settings.dev_jwt_secret,
                algorithms=["HS256"],
                issuer=DEV_ISSUER,
            )
            return _actor_from_payload(payload)
        except InvalidTokenError:
            pass
    if settings.supabase_jwt_secret:
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
                options={"verify_aud": False},
            )
            return _actor_from_payload(payload)
        except InvalidTokenError as exc:
            raise HTTPException(status_code=401, detail="invalid token") from exc
    raise HTTPException(status_code=401, detail="invalid token")
