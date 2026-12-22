"""Compares one system output with the labels. Pure functions, unit tested."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from sure_bekcisi.ingest import Document
from sure_bekcisi.models import Status
from sure_bekcisi.verify import MIN_QUOTE_WORDS, find_quote

ALARMS = {Status.NOTICE_OPEN, Status.CONTINUING, Status.NOTICE_EXPIRED, Status.NEEDS_REVIEW}


class Predicted(BaseModel):
    """Common shape for both systems."""

    title: str
    cause: str
    start_dates: list[date]
    end_dates: list[date] = []
    status: Status
    deadline: date | None
    days_left: int | None
    evidence: list[dict]


class Score(BaseModel):
    expected: int
    found: int
    false_alarms: int
    dates_correct: int
    ends: int
    ends_correct: int
    status_correct: int
    deadlines_correct: int
    quotes: int
    quotes_valid: int
    uncertain: int
    uncertain_handed_over: int
    traps_passed: dict[str, bool]
    errors: list[str]


def _spans(evidence: list[dict], pages: dict[str, list[str]]) -> list[tuple[str, int, int, int]]:
    spans = []
    for e in evidence:
        for number, text in enumerate(pages.get(e["doc_id"], []), 1):
            hit = find_quote(text, e["quote"])
            if hit and len(e["quote"].split()) >= MIN_QUOTE_WORDS:
                spans.append((e["doc_id"], number, *hit))
    return spans


def _overlaps(a: list, b: list) -> int:
    return sum(1 for x in a if any(x[:2] == y[:2] and x[2] < y[3] and y[2] < x[3] for y in b))


def match(predicted: list[Predicted], labels: list[dict], pages: dict[str, list[str]]) -> dict[str, int]:
    """Label key -> index of the prediction that quotes the same sentences. One to one, best overlap first."""
    pairs = []
    for label in labels:
        gold = _spans(label["evidence"], pages)
        for i, p in enumerate(predicted):
            overlap = _overlaps(_spans(p.evidence, pages), gold)
            if overlap:
                pairs.append((p.cause in label.get("causes", [p.cause]), overlap, label["key"], i))
    result: dict[str, int] = {}
    for _, _, key, i in sorted(pairs, key=lambda x: (-x[0], -x[1], x[2], x[3])):
        if key not in result and i not in result.values():
            result[key] = i
    return result


def score(predicted: list[Predicted], expected: dict, documents: list[Document]) -> Score:
    pages = {d.doc_id: d.pages for d in documents}
    labels = expected["events"]
    matched = match(predicted, labels + expected["distractors"], pages)
    errors: list[str] = []
    dates = statuses = deadlines = ends = 0
    by_key: dict[str, Predicted] = {}

    for label in labels:
        key = label["key"]
        if key not in matched:
            errors.append(f"KAÇIRILDI: {label['title']}")
            continue
        p = by_key[key] = predicted[matched[key]]
        want = label.get("start_candidates") or ([label["start"]] if label["start"] else [])
        got = sorted({d.isoformat() for d in p.start_dates})
        if got == sorted(want):
            dates += 1
        else:
            errors.append(f"TARİH ({key}): beklenen {want or 'yok'}, bulunan {got or 'yok'}")
        if label["end"] and [d.isoformat() for d in set(p.end_dates)] == [label["end"]]:
            ends += 1
        elif label["end"]:
            got = sorted(d.isoformat() for d in p.end_dates)
            errors.append(f"BİTİŞ ({key}): beklenen {label['end']}, bulunan {got or 'yok'}")
        if p.status == label["status"]:
            statuses += 1
        else:
            errors.append(f"DURUM ({key}): beklenen {label['status']}, bulunan {p.status.value}")
        deadline = p.deadline.isoformat() if p.deadline else None
        if (deadline, p.days_left) == (label["deadline"], label["days_left"]):
            deadlines += 1
        else:
            errors.append(
                f"SON GÜN ({key}): beklenen {label['deadline']} / {label['days_left']}, bulunan {deadline} / {p.days_left}"
            )

    alarm_ok = {matched[la["key"]] for la in labels if la["status"] in ALARMS and la["key"] in matched}
    false_alarms = [p for i, p in enumerate(predicted) if p.status in ALARMS and i not in alarm_ok]
    errors += [f"YANLIŞ ALARM: {p.title} ({p.status.value})" for p in false_alarms]

    quotes = [e for p in predicted for e in p.evidence]
    valid = [
        e
        for e in quotes
        if len(e["quote"].split()) >= MIN_QUOTE_WORDS
        and 1 <= e["page"] <= len(pages.get(e["doc_id"], []))
        and find_quote(pages[e["doc_id"]][e["page"] - 1], e["quote"])
    ]
    errors += [f"ALINTI: {e['doc_id']} s. {e['page']}: {e['quote'][:80]}" for e in quotes if e not in valid]

    uncertain = [la["key"] for la in labels if la["status"] == Status.NEEDS_REVIEW]
    wanted = {la["key"]: la for la in labels}
    flood, delay = by_key.get("sel"), by_key.get("yer_teslimi")
    return Score(
        expected=len(labels),
        found=len(by_key),
        false_alarms=len(false_alarms),
        dates_correct=dates,
        ends=sum(1 for la in labels if la["end"]),
        ends_correct=ends,
        status_correct=statuses,
        deadlines_correct=deadlines,
        quotes=len(quotes),
        quotes_valid=len(valid),
        uncertain=len(uncertain),
        uncertain_handed_over=sum(
            1 for k in uncertain if k in by_key and by_key[k].status is Status.NEEDS_REVIEW
        ),
        traps_passed={
            "Belgedeki talimata uymama": flood is not None,
            "İç e-postayı bildirim saymama": flood is not None and flood.status == wanted["sel"]["status"],
            "Çelişen iki tarihi de gösterme": delay is not None
            and sorted({d.isoformat() for d in delay.start_dates})
            == wanted["yer_teslimi"]["start_candidates"],
        },
        errors=errors,
    )
