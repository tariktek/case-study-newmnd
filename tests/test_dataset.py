"""The labels must match the documents before they can judge the agent."""

import json
from pathlib import Path

import pytest

from sure_bekcisi.ingest import read_folder
from sure_bekcisi.models import Event
from sure_bekcisi.rules import assess
from sure_bekcisi.verify import find_quote

DATA = Path(__file__).parents[1] / "data"
EXPECTED = json.loads((DATA / "project_expected.json").read_text(encoding="utf-8"))
DOCUMENTS, WARNINGS = read_folder(DATA / "project")
PAGES = {d.doc_id: d.pages for d in DOCUMENTS}


def test_folder_has_twelve_readable_documents():
    assert len(DOCUMENTS) == 12 and WARNINGS == []


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda d: d.doc_id)
def test_every_page_is_marked_synthetic(document):
    assert all("SENTETİK BELGE" in page for page in document.pages)


@pytest.mark.parametrize("item", EXPECTED["events"] + EXPECTED["distractors"], ids=lambda e: e["key"])
def test_labelled_quotes_are_on_the_labelled_page(item):
    for e in item["evidence"]:
        assert find_quote(PAGES[e["doc_id"]][e["page"] - 1], e["quote"]), e


@pytest.mark.parametrize("item", EXPECTED["events"], ids=lambda e: e["key"])
def test_labels_agree_with_the_rules(item):
    from datetime import date

    event = Event(
        id="E",
        title=item["title"],
        cause=item["causes"][0],
        start=item["start"],
        end=item["end"],
        start_candidates=item.get("start_candidates", []),
    )
    as_of, tender = date.fromisoformat(EXPECTED["as_of"]), date.fromisoformat(EXPECTED["tender_date"])
    result = assess(event, as_of=as_of, tender_date=tender).model_dump(mode="json")
    assert {k: result[k] for k in ("status", "deadline", "days_left")} == {
        k: item[k] for k in ("status", "deadline", "days_left")
    }
