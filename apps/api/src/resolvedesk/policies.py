"""Load policy markdown from the repository."""

from pathlib import Path

_DOCS = Path(__file__).resolve().parents[4] / "docs" / "policies"


def policy_dir() -> Path:
    return _DOCS


def load_policy_files() -> list[tuple[str, str, str]]:
    documents: list[tuple[str, str, str]] = []
    for path in sorted(_DOCS.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title, _, body = text.partition("\n")
        title = title.removeprefix("# ").strip()
        documents.append((path.stem, title, body.strip()))
    return documents
