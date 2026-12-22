"""Records one real run for the demo, so the public page needs no API key.

Run: uv run python scripts/record_demo.py
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from sure_bekcisi.llm import from_env
from sure_bekcisi.pipeline import run_folder

ROOT = Path(__file__).parents[1]


def main() -> None:
    load_dotenv(ROOT / ".env")
    record = run_folder(ROOT / "data" / "project", from_env(), created_at=datetime.now())
    if record.needs_review_reason:
        raise SystemExit(record.needs_review_reason)
    record.synthetic = True
    out = ROOT / "data" / "recorded" / "run.json"
    out.write_text(record.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    print(
        f"{len(record.verified.events)} olay, {sum(c.cost_usd or 0 for c in record.calls):.3f} USD -> {out}"
    )


if __name__ == "__main__":
    main()
