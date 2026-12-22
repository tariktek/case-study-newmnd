"""Local files of the app: the recorded run, reviewer decisions and live spending."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel


class Decision(BaseModel):
    decided_at: datetime
    event_id: str
    event_title: str
    as_of: date
    status: str
    action: Literal["approved", "rejected"]
    reviewer: str
    note: str = ""
    # The exact text the reviewer saw. Nothing is sent anywhere.
    draft: str


def append_decision(path: Path, decision: Decision) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(decision.model_dump_json() + "\n")


def read_decisions(path: Path) -> list[Decision]:
    if not path.exists():
        return []
    return [
        Decision.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line
    ]


def spent_usd(path: Path) -> float:
    if not path.exists():
        return 0.0
    return sum(json.loads(line)["usd"] for line in path.read_text(encoding="utf-8").splitlines() if line)


def record_spend(path: Path, usd: float, at: datetime) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps({"at": at.isoformat(), "usd": usd}) + "\n")
