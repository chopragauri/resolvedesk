"""API tests: auth, approval, SSE resume, and a checkpointer that survives a new process."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from httpx import ASGITransport
from sqlalchemy import func, select

from resolvedesk.auth import DEV_ISSUER
from resolvedesk.config import get_settings
from resolvedesk.db import session_scope
from resolvedesk.main import create_app
from resolvedesk.models import Order, Refund
from resolvedesk.store import reset_transactional_state


@pytest.fixture
async def client() -> httpx.AsyncClient:
    await reset_transactional_state()
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            yield http


async def _login(client: httpx.AsyncClient, email: str) -> str:
    response = await client.post("/auth/dev/login", json={"email": email})
    assert response.status_code == 200, response.text
    return str(response.json()["token"])


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_refund_approval_and_event_resume(client: httpx.AsyncClient) -> None:
    customer = await _login(client, "aarav.shah@example.test")
    posted = await client.post(
        "/messages",
        json={"body": "Please refund order ord_aarav_hoodie. It arrived damaged."},
        headers=_auth(customer),
    )
    assert posted.status_code == 200, posted.text
    body = posted.json()
    assert body["status"] == "waiting_approval"
    run_id = body["run_id"]

    events = await client.get(f"/runs/{run_id}/events", headers=_auth(customer))
    assert events.status_code == 200
    assert "event: node" in events.text
    first_id = events.text.split("id: ", 1)[1].split("\n", 1)[0]
    resumed = await client.get(
        f"/runs/{run_id}/events",
        headers={**_auth(customer), "Last-Event-ID": first_id},
    )
    assert f"id: {first_id}\n" not in resumed.text
    assert "id: " in resumed.text

    other = await _login(client, "priya.nair@example.test")
    hidden = await client.get(f"/tickets/{body['ticket_id']}", headers=_auth(other))
    assert hidden.status_code == 404

    agent = await _login(client, "agent@example.test")
    approved = await client.post(
        f"/runs/{run_id}/approval",
        json={"decision": "approve"},
        headers=_auth(agent),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "resolved"
    assert "We refunded" in approved.json()["reply"]

    async with session_scope("service", "") as session:
        paid = await session.scalar(
            select(func.coalesce(func.sum(Refund.amount_cents), 0)).where(Refund.order_id == "ord_aarav_hoodie")
        )
    assert int(paid or 0) == 249900


@pytest.mark.asyncio
async def test_resume_after_new_app() -> None:
    await reset_transactional_state()
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            token = await _login(http, "sara.khan@example.test")
            posted = await http.post(
                "/messages",
                json={"body": "Please refund order ord_sara_quilt."},
                headers=_auth(token),
            )
            assert posted.status_code == 200, posted.text
            run_id = posted.json()["run_id"]
            assert posted.json()["status"] == "waiting_approval"
    restarted = create_app()
    async with restarted.router.lifespan_context(restarted):
        transport = ASGITransport(app=restarted)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            agent = await _login(http, "agent@example.test")
            approved = await http.post(
                f"/runs/{run_id}/approval",
                json={"decision": "approve"},
                headers=_auth(agent),
            )
            assert approved.status_code == 200, approved.text
            assert "We refunded" in approved.json()["reply"]


@pytest.mark.asyncio
async def test_agent_cannot_approve_above_the_limit(client: httpx.AsyncClient) -> None:
    customer = await _login(client, "ananya.das@example.test")
    posted = await client.post(
        "/messages",
        json={"body": "Please cancel order ord_ananya_phone."},
        headers=_auth(customer),
    )
    assert posted.status_code == 200, posted.text
    assert posted.json()["status"] == "waiting_approval"
    run_id = posted.json()["run_id"]
    agent = await _login(client, "agent@example.test")
    denied = await client.post(
        f"/runs/{run_id}/approval",
        json={"decision": "approve"},
        headers=_auth(agent),
    )
    assert denied.status_code == 403
    supervisor = await _login(client, "supervisor@example.test")
    approved = await client.post(
        f"/runs/{run_id}/approval",
        json={"decision": "approve"},
        headers=_auth(supervisor),
    )
    assert approved.status_code == 200, approved.text
    async with session_scope("service", "") as session:
        status = await session.scalar(select(Order.status).where(Order.id == "ord_ananya_phone"))
    assert status == "cancelled"


@pytest.mark.asyncio
async def test_clarifying_question_resumes_the_same_run(client: httpx.AsyncClient) -> None:
    customer = await _login(client, "rohan.mehta@example.test")
    posted = await client.post(
        "/messages",
        json={"body": "bhai refund chahiye, item kharab hai"},
        headers=_auth(customer),
    )
    assert posted.status_code == 200, posted.text
    body = posted.json()
    assert body["status"] == "waiting_customer"
    ticket = await client.get(f"/tickets/{body['ticket_id']}", headers=_auth(customer))
    messages = ticket.json()["messages"]
    assert any(row["author_role"] == "agent" and "ord_rohan_" in row["body"] for row in messages)
    answered = await client.post(
        f"/runs/{body['run_id']}/reply",
        json={"body": "ord_rohan_headphones"},
        headers=_auth(customer),
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["status"] == "waiting_approval"
    assert answered.json()["run_id"] == body["run_id"]


@pytest.mark.asyncio
async def test_dev_login_is_absent_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DEV_AUTH_ENABLED", "true")
    monkeypatch.setenv("SEED_ON_START", "false")
    get_settings.cache_clear()
    try:
        app = create_app()
        async with app.router.lifespan_context(app):
            transport = ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
                missing = await http.post("/auth/dev/login", json={"email": "agent@example.test"})
                assert missing.status_code == 404
                token = jwt.encode(
                    {
                        "sub": "cust_aarav",
                        "role": "customer",
                        "email": "aarav.shah@example.test",
                        "iss": DEV_ISSUER,
                        "exp": datetime.now(UTC) + timedelta(hours=1),
                    },
                    "dev-only-change-me-not-for-production",
                    algorithm="HS256",
                )
                me = await http.get("/me", headers=_auth(token))
                assert me.status_code == 401
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_message_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    await reset_transactional_state()
    monkeypatch.setenv("RATE_LIMIT_MESSAGES", "1")
    get_settings.cache_clear()
    app = create_app()
    try:
        async with app.router.lifespan_context(app):
            transport = ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
                token = await _login(http, "meera.iyer@example.test")
                first = await http.post(
                    "/messages",
                    json={"body": "What is the return policy?"},
                    headers=_auth(token),
                )
                assert first.status_code == 200, first.text
                second = await http.post(
                    "/messages",
                    json={"body": "And how many days is the window?"},
                    headers=_auth(token),
                )
                assert second.status_code == 429
    finally:
        get_settings.cache_clear()
