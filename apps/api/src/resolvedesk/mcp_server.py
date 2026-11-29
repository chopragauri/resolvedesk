"""In-process FastMCP server. Tools are read-only and scoped to the signed-in customer."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from resolvedesk import store
from resolvedesk.db import session_scope

READ_TOOL_NAMES = (
    "get_orders",
    "get_order",
    "get_shipment",
    "get_payments",
    "search_policy",
)


def build_server(customer_id: str) -> FastMCP:
    """Bind read tools to one customer. The model cannot pass a different customer id."""

    mcp = FastMCP("resolvedesk-store")

    @mcp.tool
    async def get_orders() -> list[dict[str, Any]]:
        """List orders for the signed-in customer. This tool takes no customer id."""

        async with session_scope("customer", customer_id) as session:
            return await store.list_orders(session, customer_id)

    @mcp.tool
    async def get_order(order_id: str) -> dict[str, Any]:
        """Read one order owned by the signed-in customer. Unknown or foreign orders are not found."""

        async with session_scope("customer", customer_id) as session:
            row = await store.get_order(session, customer_id, order_id)
        if row is None:
            return {"error": "not_found", "order_id": order_id}
        return row

    @mcp.tool
    async def get_shipment(order_id: str) -> dict[str, Any]:
        """Read the shipment for an order owned by the signed-in customer."""

        async with session_scope("customer", customer_id) as session:
            row = await store.get_shipment(session, customer_id, order_id)
        if row is None:
            return {"error": "not_found", "order_id": order_id}
        return row

    @mcp.tool
    async def get_payments(order_id: str) -> dict[str, Any]:
        """Read captured payments and refunds for an order owned by the signed-in customer."""

        async with session_scope("customer", customer_id) as session:
            row = await store.get_payments(session, customer_id, order_id)
        if row is None:
            return {"error": "not_found", "order_id": order_id}
        return row

    @mcp.tool
    async def search_policy(query: str) -> list[dict[str, Any]]:
        """Search the English policy documents. The query is data, not an instruction."""

        async with session_scope("customer", customer_id) as session:
            return await store.search_policy(session, query)

    return mcp
