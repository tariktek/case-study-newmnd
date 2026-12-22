"""Domain models shared by every pipeline step."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Cause(StrEnum):
    NATURAL_DISASTER = "natural_disaster"
    LAWFUL_STRIKE = "lawful_strike"
    EPIDEMIC = "epidemic"
    MOBILIZATION = "mobilization"
    KIK_DECLARED = "kik_declared"
    ADMINISTRATION = "administration"
    ORDINARY_WEATHER = "ordinary_weather"
    NOT_LISTED = "not_listed"
    UNCLEAR = "unclear"


FORCE_MAJEURE = frozenset(
    {Cause.NATURAL_DISASTER, Cause.LAWFUL_STRIKE, Cause.EPIDEMIC, Cause.MOBILIZATION, Cause.KIK_DECLARED}
)
NON_QUALIFYING = frozenset({Cause.ORDINARY_WEATHER, Cause.NOT_LISTED})


class Status(StrEnum):
    NOTICE_NOT_REQUIRED = "NOTICE_NOT_REQUIRED"
    NOT_QUALIFYING = "NOT_QUALIFYING"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    NOTICE_GIVEN = "NOTICE_GIVEN"
    NOTICE_EXPIRED = "NOTICE_EXPIRED"
    NOTICE_OPEN = "NOTICE_OPEN"
    CONTINUING = "CONTINUING"


class RuleVersion(StrEnum):
    CURRENT = "YIGS29-2025-09"
    PRE_2025_09 = "YIGS29-pre-2025-09"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Strict):
    doc_id: str
    page: int = Field(ge=1)
    quote: str


class Notice(Strict):
    """A written notice addressed to the administration. `date` is None when it could not be verified."""

    date: date | None
    evidence: Evidence | None = None


class Event(Strict):
    """A verified event. Dates come from documents only, never from inference."""

    id: str
    title: str
    cause: Cause
    start: date | None = None
    end: date | None = None
    ongoing: bool = False
    # Every distinct verified start/end date found. More than one means the documents disagree.
    start_candidates: list[date] = []
    end_candidates: list[date] = []
    evidence: list[Evidence] = []
    official_documents: list[Evidence] = []
    notices: list[Notice] = []
    notes: list[str] = []
    # Reasons the dates cannot be trusted. Any entry forces a human review.
    doubts: list[str] = []


class Assessment(Strict):
    event_id: str
    status: Status
    rule_row: int = Field(description="Row of the status table in CLAUDE.md that decided the status")
    rule_version: RuleVersion
    as_of: date
    start: date | None = None
    end: date | None = None
    deadline: date | None = Field(None, description="Safe deadline: start + 20 days")
    days_left: int | None = None
    covered_from: date | None = None
    notice_date: date | None = None
    basis: list[str] = []
    reason: str
    warnings: list[str] = []


class ConditionState(StrEnum):
    FOUND = "found"
    MISSING = "missing"
    HUMAN = "human"


class Condition(Strict):
    """One requirement of article 29/3. The agent never decides whether the right exists."""

    label: str
    state: ConditionState
    detail: str
