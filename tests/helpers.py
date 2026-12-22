"""Fakes for unit tests. No test calls a real model."""

from datetime import date

from sure_bekcisi.extract import DateClaim, EventClaim, Extraction, Mention
from sure_bekcisi.ingest import Document
from sure_bekcisi.llm import SchemaError

REPORT = (
    "Rapor tarihi: 03.03.2026\nSaat 14.30 sularında Karaçay Deresi taştı ve temel\nçukuru su altında kaldı."
)
QUOTE = "Karaçay Deresi taştı ve temel çukuru su altında kaldı."
DOCS = [Document(doc_id="rapor.txt", pages=["Kapak sayfası", REPORT])]
FLOOD_DATE = DateClaim(value=date(2026, 3, 3), page=2, quote="Rapor tarihi: 03.03.2026")


def mention(**kw) -> Mention:
    base = {
        "doc_id": "rapor.txt",
        "page": 2,
        "quote": QUOTE,
        "start": FLOOD_DATE,
        "end": FLOOD_DATE,
        "state": "ended",
    }
    return Mention(**(base | kw))


def flood(**kw) -> EventClaim:
    base = {
        "title": "Dere taşkını",
        "cause": "natural_disaster",
        "mentions": [mention()],
        "official_documents": [],
        "notices": [],
    }
    return EventClaim(**(base | kw))


def extraction(*events: EventClaim) -> Extraction:
    return Extraction(tender_date=None, events=list(events))


class FakeLLM:
    """Returns queued answers. An exception in the queue is raised."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []
        self.prompts = []

    def complete(self, *, step, prompt_version, system, user, schema):
        self.prompts.append((step, system, user))
        answer = self.answers.pop(0) if self.answers else SchemaError("cevap yok")
        if isinstance(answer, Exception):
            raise answer
        return answer
