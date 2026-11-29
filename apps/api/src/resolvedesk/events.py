"""Persisted run events. Sequence numbers let a client resume with Last-Event-ID."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select

from resolvedesk.db import session_scope
from resolvedesk.models import RunEvent


async def append_event(
    run_id: str,
    customer_id: str,
    event_type: str,
    payload: dict[str, Any],
) -> int:
    async with session_scope("customer", customer_id) as session:
        current = await session.scalar(select(func.max(RunEvent.seq)).where(RunEvent.run_id == run_id))
        seq = int(current or 0) + 1
        session.add(
            RunEvent(
                id=f"evt_{uuid.uuid4().hex[:12]}",
                run_id=run_id,
                seq=seq,
                event_type=event_type,
                payload=payload,
            )
        )
        return seq


async def list_events(run_id: str, role: str, customer_id: str, after_seq: int) -> list[RunEvent]:
    async with session_scope(role, customer_id) as session:
        rows = await session.scalars(
            select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.seq > after_seq).order_by(RunEvent.seq)
        )
        return list(rows)
