"""The only module allowed to import langchain.mcp. The API is beta, so it stays behind this wrapper."""

from __future__ import annotations

import json
import warnings
from contextvars import ContextVar
from typing import Any

from langchain_core.tools import BaseTool

from resolvedesk.mcp_server import READ_TOOL_NAMES, build_server

server_var: ContextVar[Any] = ContextVar("resolvedesk_mcp_server")

_tools_var: ContextVar[list[BaseTool] | None] = ContextVar("resolvedesk_mcp_tools", default=None)


def _silence_beta_warning() -> None:
    warnings.filterwarnings(
        "ignore",
        message=r".*langchain\.mcp.*",
        category=Warning,
    )


async def load_read_tools(server: Any) -> list[BaseTool]:
    """Discover tools through MCPAdapter and refuse anything that is not a known read."""

    _silence_beta_warning()
    from langchain.mcp import MCPAdapter

    async with MCPAdapter(server) as adapter:
        discovered = await adapter.list_tools()
    names = {tool.name for tool in discovered}
    missing = [name for name in READ_TOOL_NAMES if name not in names]
    extra = sorted(names - set(READ_TOOL_NAMES))
    if missing or extra:
        raise RuntimeError(f"MCP tool mismatch missing={missing} extra={extra}")
    selected = [tool for tool in discovered if tool.name in READ_TOOL_NAMES]
    _tools_var.set(selected)
    return selected


def coerce_tool_result(result: Any) -> Any:
    if isinstance(result, str):
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"text": result}
    if isinstance(result, list) and result and isinstance(result[0], dict) and "text" in result[0]:
        return coerce_tool_result(result[0]["text"])
    return result


async def call_read_tool(name: str, arguments: dict[str, Any]) -> Any:
    if name not in READ_TOOL_NAMES:
        raise RuntimeError(f"refusing tool {name}")
    tools = _tools_var.get()
    if tools is None:
        tools = await load_read_tools(server_var.get())
    tool = next(item for item in tools if item.name == name)
    raw = await tool.ainvoke(arguments)
    return coerce_tool_result(raw)


def bind_server(customer_id: str) -> Any:
    server = build_server(customer_id)
    server_var.set(server)
    _tools_var.set(None)
    return server
