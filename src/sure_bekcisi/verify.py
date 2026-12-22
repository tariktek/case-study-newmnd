"""Checks every claim of the model against the documents. No LLM."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from pydantic import BaseModel

from .extract import DateClaim, EventClaim, Extraction, Mention, NoticeClaim
from .ingest import Document
from .models import Cause, Event, Evidence, Notice
from .rules import fmt

MIN_QUOTE_WORDS = 3

_SAME = str.maketrans(
    {"’": "'", "‘": "'", "`": "'", "“": '"', "”": '"', "„": '"', "–": "-", "—": "-", "−": "-"}
)
_INVISIBLE = {"\u00ad", "\u200b", "\u200c", "\u200d", "\ufeff"}
MONTHS = [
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
_MONTH = "|".join(MONTHS)
_TO = r"\s*(?:-|ile|ila|ilâ)\s*"
_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})[./-]\s?(\d{1,2})[./-]\s?(\d{4})(?!\d)")
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_WRITTEN = re.compile(rf"(?<!\d)(\d{{1,2}})\s+({_MONTH})\s+(\d{{4}})(?!\d)")
_NUMERIC_RANGE = re.compile(
    rf"(?<![\d./-])(\d{{1,2}})(?:[./](\d{{1,2}})(?:[./](\d{{4}}))?)?\.?{_TO}(\d{{1,2}})[./](\d{{1,2}})[./](\d{{4}})(?!\d)"
)
_WRITTEN_RANGE = re.compile(
    rf"(?<!\d)(\d{{1,2}})(?:\s+({_MONTH})(?:\s+(\d{{4}}))?)?{_TO}(\d{{1,2}})\s+({_MONTH})\s+(\d{{4}})(?!\d)"
)
_DATE = rf"\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}\s+(?:{_MONTH})\s+\d{{4}}"
_DOCUMENT_DATE = re.compile(
    rf"(?:^|\|)[ \t]*(rapor tarihi|tarih)[ \t]*(?:[:|][\s|]*|[ \t]+|\n[ \t]*)({_DATE})", re.MULTILINE
)
_EMAIL = re.compile(r"^[ \t]*(?:kimden|from)[ \t]*:", re.MULTILINE)
# The sentence itself says the event happened before the day of writing.
_RELATIVE = re.compile(r"\b(?:dün\w*|evvelki|evvelsi|önceki|geçen|geçtiğimiz)\b")

CAUSE_TITLES = {
    Cause.NATURAL_DISASTER: "Doğal afet",
    Cause.LAWFUL_STRIKE: "Kanuni grev",
    Cause.EPIDEMIC: "Genel salgın",
    Cause.MOBILIZATION: "Seferberlik",
    Cause.KIK_DECLARED: "KİK tarafından belirlenen hal",
    Cause.ADMINISTRATION: "İdare kaynaklı gecikme",
    Cause.ORDINARY_WEATHER: "Hava koşulu",
    Cause.NOT_LISTED: "Diğer gecikme",
    Cause.UNCLEAR: "Sebebi belirsiz olay",
}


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


def lower(text: str) -> str:
    """Turkish lower case. Line breaks are kept."""
    return unicodedata.normalize("NFKC", text).translate(_SAME).replace("İ", "i").replace("I", "ı").lower()


def _find(haystack: str, index: list[int], needle: str) -> tuple[int, int] | None:
    at = haystack.find(needle)
    while at != -1:
        stop = at + len(needle)
        before, after = haystack[max(0, at - 2) : at], haystack[stop : stop + 2]
        cut_left = before[-1:].isalnum() and needle[0].isalnum()
        cut_right = after[:1].isalnum() and needle[-1].isalnum()
        # "4 mm" must not match inside "112,4 mm".
        cut_left |= needle[0].isdigit() and len(before) == 2 and before[0].isdigit() and before[1] in ".,"
        cut_right |= needle[-1].isdigit() and len(after) == 2 and after[1].isdigit() and after[0] in ".,"
        if not cut_left and not cut_right:
            return index[at], index[stop - 1] + 1
        at = haystack.find(needle, at + 1)
    return None


def find_quote(text: str, quote: str) -> tuple[int, int] | None:
    """Span of the quote in `text`. Tolerates whitespace and Unicode variants, never a different word."""
    needle = _normalize(unicodedata.normalize("NFC", quote))[0].strip()
    if not needle:
        return None
    haystack, index = _normalize(text)
    hit = _find(haystack, index, needle)
    if hit is None and "- " in haystack:
        # A PDF may split a word at the end of a line: "çu-" + "kuru".
        joins = {k for m in re.finditer(r"(?<=\w)- (?=\w)", haystack) for k in (m.start(), m.start() + 1)}
        kept = [k for k in range(len(haystack)) if k not in joins]
        hit = _find("".join(haystack[k] for k in kept), [index[k] for k in kept], needle)
    return hit


def _date(year: str, month: str, day: str) -> date | None:
    try:
        return date(int(year), MONTHS.index(month) + 1 if month in MONTHS else int(month), int(day))
    except ValueError:
        return None


def ranges_in(text: str) -> list[tuple[date, date]]:
    """Date ranges such as 01-03.03.2026 or 1-3 Mart 2026."""
    lowered = lower(text)
    found = []
    for d1, m1, y1, d2, m2, y2 in _NUMERIC_RANGE.findall(lowered) + _WRITTEN_RANGE.findall(lowered):
        first, last = _date(y1 or y2, m1 or m2, d1), _date(y2, m2, d2)
        if first and last and first < last:
            found.append((first, last))
    return found


def dates_in(text: str) -> set[date]:
    """Full dates written in the text. Relative or partial dates are ignored on purpose."""
    lowered = lower(text)
    parts = [(y, m, d) for d, m, y in _NUMERIC.findall(lowered) + _WRITTEN.findall(lowered)]
    parts += _ISO.findall(lowered)
    return {d for p in parts if (d := _date(*p))} | {d for r in ranges_in(text) for d in r}


def is_email(document: Document) -> bool:
    return bool(document.pages) and bool(_EMAIL.search(lower(document.pages[0])))


def document_date(document: Document) -> tuple[date, bool] | None:
    """The day the document was written, from its own date line, and whether it is a site report."""
    text = lower(document.pages[0]) if document.pages else ""
    match = _DOCUMENT_DATE.search(text)
    if match is None:
        return None
    [written] = dates_in(match[2]) or [None]
    if written is None:
        return None
    heading = " ".join([line for line in text.splitlines() if line.strip()][:5])
    report = match[1] == "rapor tarihi" or (not is_email(document) and "rapor" in heading)
    return written, report


class _Checker:
    def __init__(self, documents: list[Document]):
        self.documents = {d.doc_id: d for d in documents}
        self.written = {d.doc_id: document_date(d) for d in documents}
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

    def check_date(self, mention: Mention, claim: DateClaim | None, *, start: bool) -> date | None:
        if claim is None:
            return None
        if not self.locate(mention.doc_id, claim.page, claim.quote, min_words=1):
            return None
        wrong_end = any(claim.value == r[1 if start else 0] for r in ranges_in(claim.quote))
        if claim.value not in dates_in(claim.quote) or wrong_end:
            self.result.issues.append(
                f"{mention.doc_id}: {claim.value.isoformat()} tarihi alıntıda bu anlamda yazmıyor, kullanılmadı: "
                f"“{claim.quote[:120]}”"
            )
            return None
        return claim.value

    def own_date(self, mention: Mention, day: date | None) -> bool:
        """The claimed date is only the day the document was written."""
        written = self.written.get(mention.doc_id)
        return bool(written and day == written[0] and day not in dates_in(mention.quote))

    def trusted(self, mention: Mention, day: date) -> bool:
        """The writing day counts as the event day only in a site report that does not point to the past."""
        if not self.own_date(mention, day):
            return True
        return self.written[mention.doc_id][1] and not _RELATIVE.search(lower(mention.quote))

    def resolve_starts(self, claims: list[tuple[Mention, date | None]], doubts: list[str]) -> list[date]:
        """Start candidates. A document that describes an event was written on or after its first day."""
        usable = [(m, d) for m, d in claims if d and self.trusted(m, d)]
        report_days = {d for m, d in usable if self.own_date(m, d)}
        stated = {d for m, d in usable if not self.own_date(m, d)}
        for mention, day in claims:
            if day and not self.trusted(mention, day):
                self.result.issues.append(
                    f"{mention.doc_id}: {day.isoformat()} belgenin yazıldığı gün, başlangıç sayılmadı."
                )
        candidates = stated | report_days
        if not candidates:
            return []

        first = min(candidates)
        for day in sorted(report_days - stated):
            if day > first:
                candidates.discard(day)
                self.result.issues.append(
                    f"{day.isoformat()} rapor günüdür, olay daha önce başlamış. Başlangıç sayılmadı."
                )

        oldest = min((w[0] for m, _ in claims if (w := self.written.get(m.doc_id))), default=None)
        if oldest and oldest < first:
            doubts.append(
                f"Olaydan {fmt(oldest)} tarihli bir belge de söz ediyor. Olay, bulunan {fmt(first)} tarihinden önce "
                "başlamış olabilir."
            )
            # Only a report day is known, so a deadline from it could be too late to be safe.
            return sorted(candidates) if stated else []
        return sorted(candidates)

    def check_notice(self, claim: NoticeClaim, notes: list[str]) -> Notice | None:
        evidence = self.locate(claim.doc_id, claim.page, claim.quote)
        if evidence is None:
            notes.append(f"{claim.doc_id}: bildirim iddiası belgede doğrulanamadı, sayılmadı.")
            return None
        if claim.recipient != "administration":
            notes.append(f"{claim.doc_id}: idareye yazılmadığı için bildirim sayılmadı.")
            return None
        if claim.channel != "written":
            notes.append(f"{claim.doc_id}: sözlü olduğu için yazılı bildirim sayılmadı.")
            return None
        written = self.written[claim.doc_id]
        if written and written[1]:
            notes.append(f"{claim.doc_id}: günlük rapor bildirim sayılmadı.")
            return None
        if is_email(self.documents[claim.doc_id]):
            notes.append(
                f"{claim.doc_id}: e-posta. Muhatabını ve yazılı bildirim sayılıp sayılmayacağını kontrol edin."
            )
            return Notice(date=None, evidence=evidence)
        # The notice date is the date of the letter, never another date that the letter mentions.
        if written and claim.date and claim.date.value == written[0]:
            return Notice(date=written[0], evidence=evidence)
        notes.append(f"{claim.doc_id}: bildirimin tarihi doğrulanamadı.")
        return Notice(date=None, evidence=evidence)


def _title(claim: EventClaim, issues: list[str]) -> str:
    """Titles are free model text, so they must not carry a date."""
    if not dates_in(claim.title) and not re.search(rf"\b(?:{_MONTH}|son gün|bildirim)", lower(claim.title)):
        return claim.title
    issues.append(f"Tarih veya süre içeren başlık değiştirildi: “{claim.title[:120]}”")
    return CAUSE_TITLES[claim.cause]


def _check_event(claim: EventClaim, event_id: str, checker: _Checker) -> Event | None:
    doubts: list[str] = []
    notes: list[str] = []
    evidence: list[Evidence] = []
    kept: list[Mention] = []
    starts: list[tuple[Mention, date | None]] = []
    ends: set[date] = set()
    unproven: list[tuple[str, date, bool]] = []

    for mention in claim.mentions:
        found = checker.locate(mention.doc_id, mention.page, mention.quote)
        start = checker.check_date(mention, mention.start, start=True) if found else None
        end = checker.check_date(mention, mention.end, start=False) if found else None
        unproven += [(mention.doc_id, mention.start.value, True)] if mention.start and not start else []
        unproven += [(mention.doc_id, mention.end.value, False)] if mention.end and not end else []
        if found is None:
            continue
        evidence.append(found)
        kept.append(mention)
        starts.append((mention, start))
        if end and checker.trusted(mention, end):
            ends.add(end)
    if not evidence:
        return None

    start_candidates = checker.resolve_starts(starts, doubts)
    end_candidates = sorted(ends)
    for doc_id, day, is_start in unproven:
        if day not in (start_candidates if is_start else end_candidates):
            kind = "başlangıç" if is_start else "bitiş"
            doubts.append(f"{doc_id}: {fmt(day)} {kind} tarihi belgede doğrulanamadı. Belgeyi kontrol edin.")
    ongoing = [m for m in kept if m.state == "ongoing"]
    for mention in ongoing if end_candidates else []:
        written = checker.written[mention.doc_id]
        if written is None or written[0] > end_candidates[-1]:
            doubts.append(f"{mention.doc_id}: olayın sürdüğünü yazıyor, başka bir belge ise bittiğini.")

    notices = [n for n in (checker.check_notice(c, notes) for c in claim.notices) if n]
    official = [e for e in (checker.locate(c.doc_id, c.page, c.quote) for c in claim.official_documents) if e]
    return Event(
        id=event_id,
        title=_title(claim, checker.result.issues),
        cause=claim.cause,
        start=start_candidates[0] if len(start_candidates) == 1 else None,
        end=end_candidates[0] if len(end_candidates) == 1 else None,
        ongoing=bool(ongoing) and not end_candidates and all(m.state != "ended" for m in kept),
        start_candidates=start_candidates,
        end_candidates=end_candidates,
        evidence=evidence,
        official_documents=official,
        notices=notices,
        notes=list(dict.fromkeys(notes)),
        doubts=list(dict.fromkeys(doubts)),
    )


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
        event = _check_event(claim, f"E{len(result.events) + 1}", checker)
        if event:
            result.events.append(event)
        else:
            reason = "Alıntıların hiçbiri belgelerde bulunamadı."
            result.rejected.append(Rejection(title=_title(claim, result.issues), reason=reason))
    return result
