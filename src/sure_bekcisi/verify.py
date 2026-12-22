"""Checks every claim of the model against the documents. No LLM."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from pydantic import BaseModel

from .extract import DateClaim, Extraction, Mention, NoticeClaim
from .ingest import Document
from .models import Event, Evidence, Notice

MIN_QUOTE_WORDS = 3

_SAME = str.maketrans(
    {"’": "'", "‘": "'", "`": "'", "“": '"', "”": '"', "„": '"', "–": "-", "—": "-", "−": "-"}
)
_INVISIBLE = {"\u00ad", "\u200b", "\u200c", "\u200d", "\ufeff"}
_MONTHS = [
    "ocak",
    "şubat",
    "mart",
    "nisan",
    "mayıs",
    "haziran",
    "temmuz",
    "ağustos",
    "eylül",
    "ekim",
    "kasım",
    "aralık",
]
_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?!\d)")
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_WRITTEN = re.compile(rf"(?<!\d)(\d{{1,2}})\s+({'|'.join(_MONTHS)})\s+(\d{{4}})(?!\d)")

_DOCUMENT_DATE = re.compile(r"^\s*(?:rapor tarihi|tarih)\s*:(.*)$", re.IGNORECASE | re.MULTILINE)


class Rejection(BaseModel):
    title: str
    reason: str


class VerifiedFolder(BaseModel):
    events: list[Event] = []
    rejected: list[Rejection] = []
    issues: list[str] = []
    tender_date: date | None = None
    tender_evidence: Evidence | None = None
    quotes_checked: int = 0
    quotes_rejected: int = 0


def _normalize(text: str) -> tuple[str, list[int]]:
    """Normalized text plus the source index of each character."""
    chars: list[str] = []
    index: list[int] = []
    for i, raw in enumerate(text):
        if raw in _INVISIBLE:
            continue
        for c in unicodedata.normalize("NFKC", raw).translate(_SAME):
            if c.isspace():
                if not chars or chars[-1] == " ":
                    continue
                c = " "
            chars.append(c)
            index.append(i)
    return "".join(chars), index


def find_quote(text: str, quote: str) -> tuple[int, int] | None:
    """Span of the quote in `text`. Tolerates whitespace and Unicode variants, never a different word."""
    needle = _normalize(unicodedata.normalize("NFC", quote))[0].strip()
    if not needle:
        return None
    haystack, index = _normalize(text)
    at = haystack.find(needle)
    while at != -1:
        stop = at + len(needle)
        cut_left = at > 0 and haystack[at - 1].isalnum() and needle[0].isalnum()
        cut_right = stop < len(haystack) and haystack[stop].isalnum() and needle[-1].isalnum()
        if not cut_left and not cut_right:
            return index[at], index[stop - 1] + 1
        at = haystack.find(needle, at + 1)
    return None


def dates_in(text: str) -> set[date]:
    """Full dates written in the text. Relative or partial dates are ignored on purpose."""
    lowered = _normalize(text)[0].replace("İ", "i").replace("I", "ı").lower()
    parts = [(y, m, d) for d, m, y in _NUMERIC.findall(lowered)]
    parts += _ISO.findall(lowered)
    parts += [(y, _MONTHS.index(m) + 1, d) for d, m, y in _WRITTEN.findall(lowered)]
    found = set()
    for y, m, d in parts:
        try:
            found.add(date(int(y), int(m), int(d)))
        except ValueError:
            continue
    return found


def document_date(document: Document) -> date | None:
    """The day the document was written, from its own date line."""
    for line in _DOCUMENT_DATE.findall(document.pages[0] if document.pages else ""):
        found = dates_in(line)
        if len(found) == 1:
            return found.pop()
    return None


class _Checker:
    def __init__(self, documents: list[Document]):
        self.documents = {d.doc_id: d for d in documents}
        self.result = VerifiedFolder()

    def locate(
        self, doc_id: str, page: int, quote: str, *, min_words: int = MIN_QUOTE_WORDS
    ) -> Evidence | None:
        """Finds the quote in its document. A wrong page number is corrected and recorded."""
        self.result.quotes_checked += 1
        document = self.documents.get(doc_id)
        problem = None
        if document is None:
            problem = "belge klasörde yok"
        elif len(quote.split()) < min_words:
            problem = "alıntı çok kısa"
        else:
            pages = [n for n, text in enumerate(document.pages, 1) if find_quote(text, quote)]
            if page in pages:
                return Evidence(doc_id=doc_id, page=page, quote=quote)
            if pages:
                self.result.issues.append(f"{doc_id}: sayfa {page} yerine {pages[0]} olarak düzeltildi.")
                return Evidence(doc_id=doc_id, page=pages[0], quote=quote)
            problem = "alıntı belgede yok"
        self.result.quotes_rejected += 1
        self.result.issues.append(f"{doc_id}, s. {page}: {problem}: “{quote[:120]}”")
        return None

    def check_date(self, doc_id: str, claim: DateClaim | None) -> date | None:
        if claim is None:
            return None
        if not self.locate(doc_id, claim.page, claim.quote, min_words=1):
            return None
        if claim.value not in dates_in(claim.quote):
            self.result.issues.append(
                f"{doc_id}: {claim.value.isoformat()} tarihi alıntıda yazmıyor, kullanılmadı: “{claim.quote[:120]}”"
            )
            return None
        return claim.value

    def drop_report_days(self, starts: list[tuple[Mention, date | None]]) -> set[date]:
        """Removes start dates that only say when a report was written.

        A daily report's own date may be the start of what it describes. It cannot be when an older document
        already describes the event, or when another document states an earlier start.
        """
        written = {m.doc_id: document_date(self.documents[m.doc_id]) for m, _ in starts}
        report_days = [
            (m, d) for m, d in starts if d and d == written[m.doc_id] and d not in dates_in(m.quote)
        ]
        stated = {d for m, d in starts if d and (m, d) not in report_days}
        earliest = min(stated | {d for d in written.values() if d}, default=None)
        kept = set(stated)
        for mention, day in report_days:
            if earliest and earliest < day:
                self.result.issues.append(
                    f"{mention.doc_id}: {day.isoformat()} rapor günüdür, olay daha önce başlamış. Başlangıç sayılmadı."
                )
            else:
                kept.add(day)
        return kept

    def check_notice(self, claim: NoticeClaim, notes: list[str]) -> Notice | None:
        evidence = self.locate(claim.doc_id, claim.page, claim.quote)
        if evidence is None:
            return None
        if claim.recipient != "administration":
            notes.append(f"{claim.doc_id}: idareye yazılmadığı için bildirim sayılmadı.")
            return None
        if claim.channel != "written":
            notes.append(f"{claim.doc_id}: sözlü olduğu için yazılı bildirim sayılmadı.")
            return None
        return Notice(date=self.check_date(claim.doc_id, claim.date), evidence=evidence)


def verify(extraction: Extraction, documents: list[Document]) -> VerifiedFolder:
    checker = _Checker(documents)
    result = checker.result

    tender = extraction.tender_date
    if tender:
        evidence = checker.locate(tender.doc_id, tender.page, tender.quote)
        if evidence and tender.value in dates_in(tender.quote):
            result.tender_date, result.tender_evidence = tender.value, evidence
        elif evidence:
            result.issues.append("İhale ilan tarihi alıntıda yazmıyor, kullanılmadı.")

    for claim in extraction.events:
        evidence, starts, ends, states = [], [], set(), set()
        for mention in claim.mentions:
            found = checker.locate(mention.doc_id, mention.page, mention.quote)
            if found is None:
                continue
            evidence.append(found)
            states.add(mention.state)
            starts.append((mention, checker.check_date(mention.doc_id, mention.start)))
            ends.add(checker.check_date(mention.doc_id, mention.end))
        if not evidence:
            result.rejected.append(
                Rejection(title=claim.title, reason="Alıntıların hiçbiri belgelerde bulunamadı.")
            )
            continue

        start_candidates = sorted(checker.drop_report_days(starts))
        end_candidates = sorted(d for d in ends if d)
        notes: list[str] = []
        notices = [n for n in (checker.check_notice(c, notes) for c in claim.notices) if n]
        official = [
            e for e in (checker.locate(c.doc_id, c.page, c.quote) for c in claim.official_documents) if e
        ]
        result.events.append(
            Event(
                id=f"E{len(result.events) + 1}",
                title=claim.title,
                cause=claim.cause,
                start=start_candidates[0] if len(start_candidates) == 1 else None,
                end=end_candidates[0] if len(end_candidates) == 1 else None,
                ongoing="ongoing" in states and "ended" not in states and not end_candidates,
                start_candidates=start_candidates,
                end_candidates=end_candidates,
                evidence=evidence,
                official_documents=official,
                notices=notices,
                notes=list(dict.fromkeys(notes)),
            )
        )
    return result
