"""Connects the steps and keeps a trace. The model never sees the evaluation date."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel

from .draft import DRAFTABLE, NarrativeResult, write_narrative
from .extract import Extraction, extract
from .ingest import Document, read_folder
from .llm import LLM, CallRecord, LLMError
from .models import FORCE_MAJEURE, Assessment, Event, Status
from .rules import assess
from .verify import VerifiedFolder, verify


class TraceStep(BaseModel):
    step: str
    detail: str


class RunRecord(BaseModel):
    """Everything one run produced. Assessments are not stored: they depend on `as_of`."""

    created_at: datetime
    synthetic: bool = False
    documents: list[str] = []
    ingest_warnings: list[str] = []
    extraction: Extraction | None = None
    verified: VerifiedFolder = VerifiedFolder()
    narratives: dict[str, NarrativeResult] = {}
    calls: list[CallRecord] = []
    trace: list[TraceStep] = []
    # Set when the folder could not be processed. The whole folder then needs a human review.
    needs_review_reason: str | None = None


def run_folder(folder: Path, llm: LLM, *, created_at: datetime, narratives: bool = True) -> RunRecord:
    documents, warnings = read_folder(folder)
    return run_documents(
        documents, llm, created_at=created_at, ingest_warnings=warnings, narratives=narratives
    )


def run_documents(
    documents: list[Document],
    llm: LLM,
    *,
    created_at: datetime,
    ingest_warnings: list[str] | None = None,
    narratives: bool = True,
) -> RunRecord:
    record = RunRecord(
        created_at=created_at,
        documents=[d.doc_id for d in documents],
        ingest_warnings=ingest_warnings or [],
    )
    first_call = len(llm.calls)

    def trace(step: str, detail: str) -> None:
        record.trace.append(TraceStep(step=step, detail=detail))

    trace("ingest", f"{len(documents)} belge, {sum(len(d.pages) for d in documents)} sayfa okundu.")
    if not documents:
        record.needs_review_reason = "Klasörde okunabilir belge yok."
        return record

    try:
        record.extraction = extract(documents, llm)
    except LLMError as exc:
        record.needs_review_reason = f"Olaylar çıkarılamadı: {exc}"
        record.calls = llm.calls[first_call:]
        trace("extract", record.needs_review_reason)
        return record
    trace("extract", f"{len(record.extraction.events)} olay iddiası çıkarıldı.")

    record.verified = verified = verify(record.extraction, documents)
    trace(
        "verify",
        f"{verified.quotes_checked} alıntı kontrol edildi, {verified.quotes_rejected} alıntı ve "
        f"{len(verified.rejected)} olay reddedildi.",
    )

    if narratives:
        # Force majeure with a known start can become draftable on some evaluation day.
        for event in verified.events:
            if event.cause in FORCE_MAJEURE and event.start:
                record.narratives[event.id] = result = write_narrative(event, llm)
                trace(
                    "draft",
                    f"{event.id}: "
                    + (
                        "açıklama yazıldı."
                        if result.from_model
                        else f"alıntılar kullanıldı. {result.problem}"
                    ),
                )

    record.calls = llm.calls[first_call:]
    return record


_ORDER = {
    Status.NOTICE_OPEN: 0,
    Status.CONTINUING: 0,
    Status.NEEDS_REVIEW: 1,
    Status.NOTICE_EXPIRED: 2,
    Status.NOTICE_GIVEN: 3,
    Status.NOTICE_NOT_REQUIRED: 4,
    Status.NOT_QUALIFYING: 5,
}


def assess_run(record: RunRecord, as_of: date) -> list[tuple[Event, Assessment]]:
    """Applies the rules for one evaluation day, most urgent first. No model call."""
    pairs = [
        (e, assess(e, as_of=as_of, tender_date=record.verified.tender_date)) for e in record.verified.events
    ]

    def urgency(pair: tuple[Event, Assessment]) -> tuple[int, int]:
        assessment = pair[1]
        if assessment.status is Status.CONTINUING:
            return 0, 0  # every day without a notice loses a day
        return _ORDER[assessment.status], assessment.days_left if assessment.days_left is not None else 10_000

    return sorted(pairs, key=urgency)


def is_draftable(assessment: Assessment) -> bool:
    return assessment.status in DRAFTABLE
