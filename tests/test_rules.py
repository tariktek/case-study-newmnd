import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from sure_bekcisi.models import Assessment, Cause, Event, Notice, RuleVersion, Status
from sure_bekcisi.rules import assess, select_rule_version

CASES = sorted((Path(__file__).parents[1] / "data" / "cases").glob("case_*.json"))
D = date
START = D(2026, 3, 3)
TENDER = D(2025, 10, 6)


def make(**kw) -> Event:
    return Event(**({"id": "E", "title": "Sel", "cause": Cause.NATURAL_DISASTER} | kw))


def run(event: Event, as_of: date, tender: date | None = TENDER) -> Assessment:
    return assess(event, as_of=as_of, tender_date=tender)


def test_all_ten_cases_are_present():
    assert len(CASES) == 10


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_rule_case(path):
    case = json.loads(path.read_text(encoding="utf-8"))
    tender = date.fromisoformat(case["tender_date"])
    result = run(Event(**case["event"]), date.fromisoformat(case["as_of"]), tender)
    actual = result.model_dump(mode="json")
    assert {k: actual[k] for k in case["expected"]} == case["expected"]


def test_notice_on_the_last_day_is_in_time_and_one_day_later_is_not():
    on_time = make(start=START, end=START, notices=[Notice(date=START + timedelta(20))])
    late = make(start=START, end=START, notices=[Notice(date=START + timedelta(21))])
    assert run(on_time, D(2026, 4, 1)).status is Status.NOTICE_GIVEN
    assert run(late, D(2026, 4, 1)).status is Status.NOTICE_EXPIRED


def test_late_notice_within_20_days_of_the_end_goes_to_review():
    event = make(start=D(2026, 4, 1), end=D(2026, 4, 15), notices=[Notice(date=D(2026, 4, 28))])
    result = run(event, D(2026, 5, 20))
    assert (result.status, result.rule_row) == (Status.NEEDS_REVIEW, 6)


def test_earliest_notice_decides():
    event = make(start=START, end=START, notices=[Notice(date=D(2026, 4, 20)), Notice(date=D(2026, 3, 10))])
    assert run(event, D(2026, 5, 1)).status is Status.NOTICE_GIVEN


def test_unverified_notice_date_goes_to_review_instead_of_open():
    event = make(start=START, end=START, notices=[Notice(date=None)])
    assert run(event, D(2026, 3, 18)).status is Status.NEEDS_REVIEW


def test_notice_dated_after_as_of_does_not_exist_yet():
    event = make(start=START, end=START, notices=[Notice(date=D(2026, 3, 20))])
    assert run(event, D(2026, 3, 18)).status is Status.NOTICE_OPEN


def test_conflicting_start_dates_go_to_review_with_the_earliest_safe_deadline():
    event = make(start_candidates=[D(2026, 3, 5), START], end=D(2026, 3, 5))
    result = run(event, D(2026, 3, 18))
    assert result.status is Status.NEEDS_REVIEW
    assert result.start is None
    assert result.deadline == D(2026, 3, 23)


@pytest.mark.parametrize(
    "kw",
    [
        {"start": START, "end": D(2026, 3, 1)},
        {"start": START, "end": START, "notices": [Notice(date=D(2026, 3, 1))]},
        {"start": START, "end_candidates": [D(2026, 3, 4), D(2026, 3, 9)]},
    ],
    ids=["end-before-start", "notice-before-start", "two-end-dates"],
)
def test_contradictory_dates_go_to_review(kw):
    assert run(make(**kw), D(2026, 3, 25)).rule_row == 3


def test_event_starting_after_as_of_goes_to_review():
    assert run(make(start=START, end=START), D(2026, 3, 1)).status is Status.NEEDS_REVIEW


def test_unknown_end_is_not_assumed_to_be_ongoing_or_finished():
    event = make(start=START)
    assert run(event, D(2026, 3, 18)).status is Status.NOTICE_OPEN
    assert run(event, D(2026, 6, 1)).status is Status.NEEDS_REVIEW


def test_event_that_ends_after_as_of_is_still_continuing_on_that_day():
    event = make(start=D(2026, 4, 1), end=D(2026, 5, 20))
    result = run(event, D(2026, 5, 10))
    assert (result.status, result.covered_from) == (Status.CONTINUING, D(2026, 4, 20))


def test_unclear_cause_goes_to_review():
    assert run(make(cause=Cause.UNCLEAR, start=START, end=START), D(2026, 3, 18)).rule_row == 3


def test_administration_delay_needs_no_notice_even_with_conflicting_dates():
    event = make(cause=Cause.ADMINISTRATION, start_candidates=[D(2026, 2, 16), D(2026, 2, 20)], ongoing=True)
    result = run(event, D(2026, 3, 18))
    assert result.status is Status.NOTICE_NOT_REQUIRED
    assert any("16.02.2026" in w and "20.02.2026" in w for w in result.warnings)


def test_rule_version_follows_the_tender_date():
    assert select_rule_version(D(2025, 8, 31))[0] is RuleVersion.PRE_2025_09
    assert select_rule_version(D(2025, 9, 1))[0] is RuleVersion.CURRENT
    assert select_rule_version(D(2025, 9, 1))[1] == []


@pytest.mark.parametrize("tender", [None, D(2025, 8, 31)])
def test_uncertain_rule_version_is_never_silent(tender):
    result = run(make(start=START, end=START), D(2026, 3, 18), tender)
    assert any("şartname" in w for w in result.warnings)


def test_holiday_warning_is_shown_when_there_is_a_deadline():
    assert any("tatil" in w for w in run(make(start=START, end=START), D(2026, 3, 18)).warnings)
