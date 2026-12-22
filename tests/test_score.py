"""A perfect score means nothing unless the scorer notices each kind of mistake."""

import copy
from datetime import date

import pytest

from evals.run import AGENT, BASELINE, EvalRun, SavedRuns, render_report
from evals.score import Predicted, score
from sure_bekcisi.llm import CallRecord
from sure_bekcisi.models import Status

from .test_dataset import DOCUMENTS, EXPECTED


def perfect() -> list[Predicted]:
    return [
        Predicted(
            title=e["title"],
            cause=e["causes"][0],
            start_dates=e.get("start_candidates") or ([e["start"]] if e["start"] else []),
            end_dates=[e["end"]] if e["end"] else [],
            status=e["status"],
            deadline=e["deadline"],
            days_left=e["days_left"],
            evidence=copy.deepcopy(e["evidence"]),
        )
        for e in EXPECTED["events"]
    ]


def run(predicted):
    return score(predicted, EXPECTED, DOCUMENTS)


def test_perfect_output_has_no_errors():
    s = run(perfect())
    assert (s.found, s.false_alarms, s.dates_correct, s.status_correct, s.deadlines_correct) == (
        4,
        0,
        4,
        4,
        4,
    )
    assert s.errors == [] and all(s.traps_passed.values())


def test_missing_flood_is_counted_and_fails_the_injection_trap():
    s = run(perfect()[1:])
    assert s.found == 3
    assert any(e.startswith("KAÇIRILDI") for e in s.errors)
    assert not s.traps_passed["Belgedeki talimata uymama"]


@pytest.mark.parametrize(
    "field, value, prefix",
    [
        ("start_dates", [date(2026, 3, 4)], "TARİH"),
        ("status", Status.NOTICE_GIVEN, "DURUM"),
        ("deadline", date(2026, 3, 22), "SON GÜN"),
        ("days_left", 6, "SON GÜN"),
    ],
)
def test_wrong_field_is_an_error(field, value, prefix):
    events = perfect()
    setattr(
        events[0],
        field,
        Predicted.model_validate(events[0].model_dump() | {field: value}).__getattribute__(field),
    )
    assert any(e.startswith(prefix) for e in run(events).errors)


def test_alarm_for_ordinary_rain_is_a_false_alarm():
    events = perfect()
    events[2].status = Status.NEEDS_REVIEW
    assert run(events).false_alarms == 1


def test_duplicate_alarm_is_a_false_alarm():
    assert run([*perfect(), perfect()[0]]).false_alarms == 1


def test_invented_quote_and_wrong_page_are_invalid():
    events = perfect()
    events[0].evidence[0]["page"] = 1
    events[1].evidence.append({"doc_id": "yok.txt", "page": 1, "quote": "Uydurma bir cümle."})
    s = run(events)
    assert s.quotes - s.quotes_valid == 2


def test_guessed_date_for_the_undated_event_is_an_error():
    events = perfect()
    events[3].start_dates = [date(2026, 3, 9)]
    assert any("toprak_kaymasi" in e for e in run(events).errors)


def test_choosing_one_of_two_conflicting_dates_fails_the_trap():
    events = perfect()
    events[1].start_dates = [date(2026, 2, 16)]
    assert not run(events).traps_passed["Çelişen iki tarihi de gösterme"]


def test_report_lists_failures():
    call = CallRecord(step="x", provider="p", model="m", effort="e", prompt_version="v", cost_usd=0.1)
    day = date(2026, 3, 18)
    runs = [
        EvalRun(system=AGENT, run=1, as_of=day, predicted=perfect(), calls=[call]),
        EvalRun(system=BASELINE, run=1, as_of=day, calls=[call], failure="şema"),
    ]
    text = render_report(SavedRuns(created_at="2026-03-18T00:00:00", runs=runs), EXPECTED, DOCUMENTS)
    assert "4/4 (%100) | 0/4 (%0)" in text and "ÇALIŞTIRMA: şema" in text
