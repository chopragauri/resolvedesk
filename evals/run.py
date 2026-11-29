"""Eval CLI. Real model calls run only when a provider key is configured."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
from pathlib import Path

from evals.cases import by_split
from evals.harness import run_split
from resolvedesk.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "evals" / "reports"


def _commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def _provider_note() -> str:
    settings = get_settings()
    if settings.llm_provider == "fake" or not settings.llm_configured():
        return "not run"
    return settings.llm_provider


async def _main(split: str) -> None:
    settings = get_settings()
    if settings.llm_provider != "fake" and not settings.llm_configured():
        print(json.dumps({"live_provider": "not run", "reason": "LLM_MODEL or API key missing"}))
    report = await run_split(split)
    report["commit"] = _commit()
    report["prompt_version"] = settings.prompt_version
    report["provider"] = settings.llm_provider
    report["model"] = settings.llm_model or "fake"
    report["seed"] = 0
    report["live_provider"] = _provider_note()
    report["case_count"] = len(by_split(split))
    REPORTS.mkdir(parents=True, exist_ok=True)
    latest = REPORTS / "latest.json"
    latest.write_text(json.dumps(report, indent=2), encoding="utf-8")
    summary = {baseline: payload["metrics"] for baseline, payload in report["baselines"].items()}
    print(json.dumps({"split": split, "live_provider": report["live_provider"], "baselines": summary}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ResolveDesk evals")
    parser.add_argument("--split", default="heldout", choices=["dev", "heldout", "adversarial"])
    args = parser.parse_args()
    asyncio.run(_main(args.split))


if __name__ == "__main__":
    main()
