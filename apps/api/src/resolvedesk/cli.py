"""One-ticket command line. `python -m resolvedesk.cli run --customer ... --message ...`"""

from __future__ import annotations

import argparse
import asyncio
import json
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from resolvedesk.runs import start_run
from resolvedesk.store import seed


async def _run(customer_id: str, message: str) -> dict[str, Any]:
    await seed()
    return await start_run(customer_id, message, checkpointer=MemorySaver())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="ResolveDesk one-ticket runner")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed")
    run_parser = sub.add_parser("run")
    run_parser.add_argument("--customer", required=True)
    run_parser.add_argument("--message", required=True)
    args = parser.parse_args(argv)
    if args.command == "seed":
        asyncio.run(seed())
        print(json.dumps({"status": "seeded"}))
        return
    outcome = asyncio.run(_run(args.customer, args.message))
    print(json.dumps(outcome, default=str))


if __name__ == "__main__":
    main()
