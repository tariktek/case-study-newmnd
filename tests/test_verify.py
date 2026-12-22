from datetime import date

import pytest

from sure_bekcisi.extract import DateClaim, NoticeClaim, TenderClaim
from sure_bekcisi.ingest import Document
from sure_bekcisi.verify import dates_in, find_quote, verify

from .helpers import DOCS, FLOOD_DATE, extraction, flood, mention


@pytest.mark.parametrize(
    "text, quote",
    [
        ("temel\n  çukuru   doldu", "temel çukuru doldu"),
        ("Belediye’nin “acil” yazısı – ek", 'Belediye\'nin "acil" yazısı - ek'),
        ("c\u0327ukur su altında", "çukur su altında"),
        ("İdare\u00a0yazısı geldi", "İdare yazısı geldi"),
        ("temel çu\u00adkuru doldu", "temel çukuru doldu"),
    ],
    ids=["whitespace", "quotes-dashes", "decomposed", "nbsp", "soft-hyphen"],
)
def test_quote_tolerates_whitespace_and_unicode(text, quote):
    import unicodedata

    assert find_quote(unicodedata.normalize("NFC", text), quote)


@pytest.mark.parametrize(
    "quote",
    [
        "temel çukuru boşaldı",
        "temel cukuru doldu",
        "çukuru temel doldu",
        "temel çukuru dol",
        "emel çukuru doldu",
        "  ",
    ],
    ids=["word", "letter", "order", "cut-right", "cut-left", "blank"],
)
def test_quote_does_not_tolerate_different_words(quote):
    assert find_quote("dün temel çukuru doldu", quote) is None


def test_span_points_to_the_original_text():
    text = "Not: temel\n\n çukuru doldu."
    start, stop = find_quote(text, "temel çukuru doldu")
    assert text[start:stop] == "temel\n\n çukuru doldu"


def test_dates_in_reads_full_dates_only():
    text = (
        "03.03.2026, 4/3/2026, 2026-03-05, 6 Mart 2026, 7 MART 2026, geçen hafta, 8 Mart, 31.02.2026, 112,4"
    )
    assert dates_in(text) == {date(2026, 3, d) for d in (3, 4, 5, 6, 7)}


def test_verified_event_keeps_date_and_evidence():
    event = verify(extraction(flood()), DOCS).events[0]
    assert (event.start, event.end, event.evidence[0].page) == (date(2026, 3, 3), date(2026, 3, 3), 2)


def test_quote_that_is_not_in_the_document_rejects_the_event_with_a_reason():
    fake = flood(title="Uydurma deprem", mentions=[mention(quote="Şantiyede şiddetli deprem hasarı oluştu.")])
    result = verify(extraction(fake), DOCS)
    assert result.events == []
    assert result.rejected[0].title == "Uydurma deprem"
    assert "bulunamadı" in result.rejected[0].reason
    assert any("alıntı belgede yok" in i for i in result.issues)


def test_unknown_document_and_too_short_quotes_are_rejected():
    bad = flood(mentions=[mention(doc_id="yok.txt"), mention(quote="taştı")])
    result = verify(extraction(bad), DOCS)
    assert result.events == [] and result.quotes_rejected == 2


def test_wrong_page_is_corrected_and_recorded():
    result = verify(extraction(flood(mentions=[mention(page=1)])), DOCS)
    assert result.events[0].evidence[0].page == 2
    assert any("düzeltildi" in i for i in result.issues)


def test_date_that_is_not_written_in_its_quote_is_dropped():
    wrong = DateClaim(value=date(2026, 3, 2), page=2, quote=FLOOD_DATE.quote)
    result = verify(extraction(flood(mentions=[mention(start=wrong, end=None)])), DOCS)
    assert result.events[0].start is None
    assert any("bu anlamda yazmıyor" in i for i in result.issues)
    assert any("02.03.2026" in d for d in result.events[0].doubts)


def test_two_documents_with_different_dates_keep_both_candidates():
    docs = [*DOCS, Document(doc_id="mail.txt", pages=["05.03.2026 günü dere taştı ve çukur doldu."])]
    other = mention(
        doc_id="mail.txt",
        page=1,
        quote="günü dere taştı ve çukur doldu",
        start=DateClaim(value=date(2026, 3, 5), page=1, quote="05.03.2026 günü"),
        end=None,
    )
    event = verify(extraction(flood(mentions=[mention(), other])), docs).events[0]
    assert event.start is None
    assert event.start_candidates == [date(2026, 3, 3), date(2026, 3, 5)]


NOTICE_DOCS = [
    *DOCS,
    Document(
        doc_id="yazi.txt", pages=["Belediye Başkanlığına\nTarih: 10.03.2026\nTaşkını bilgilerinize sunarız."]
    ),
]


def notice(**kw) -> NoticeClaim:
    base = {
        "doc_id": "yazi.txt",
        "page": 1,
        "quote": "Taşkını bilgilerinize sunarız.",
        "recipient": "administration",
        "channel": "written",
        "date": DateClaim(value=date(2026, 3, 10), page=1, quote="Tarih: 10.03.2026"),
    }
    return NoticeClaim(**(base | kw))


def test_written_notice_to_the_administration_counts():
    event = verify(extraction(flood(notices=[notice()])), NOTICE_DOCS).events[0]
    assert [n.date for n in event.notices] == [date(2026, 3, 10)]


@pytest.mark.parametrize("kw", [{"recipient": "internal"}, {"recipient": "other"}, {"channel": "oral"}])
def test_internal_or_oral_message_is_not_a_notice(kw):
    event = verify(extraction(flood(notices=[notice(**kw)])), NOTICE_DOCS).events[0]
    assert event.notices == [] and event.notes


def test_notice_with_an_invented_quote_does_not_count():
    event = verify(
        extraction(flood(notices=[notice(quote="Süre uzatımı talep ederiz.")])), NOTICE_DOCS
    ).events[0]
    assert event.notices == []


def test_ongoing_needs_a_document_and_no_end():
    ongoing = verify(extraction(flood(mentions=[mention(end=None, state="ongoing")])), DOCS).events[0]
    contradicted = verify(
        extraction(flood(mentions=[mention(end=None, state="ongoing"), mention(end=None, state="ended")])),
        DOCS,
    ).events[0]
    assert ongoing.ongoing and not contradicted.ongoing


def test_tender_date_must_be_in_its_quote():
    docs = [Document(doc_id="s.txt", pages=["İhale ilan tarihi: 06.10.2025"])]
    claim = {"doc_id": "s.txt", "page": 1, "quote": "İhale ilan tarihi: 06.10.2025"}
    good, bad = extraction(), extraction()
    good.tender_date = TenderClaim(value=date(2025, 10, 6), **claim)
    bad.tender_date = TenderClaim(value=date(2025, 6, 10), **claim)
    assert verify(good, docs).tender_date == date(2025, 10, 6)
    assert verify(bad, docs).tender_date is None


REPORT_DAY_DOCS = [
    Document(doc_id="mail.txt", pages=["Tarih: 16.03.2026\nGeçen hafta yolda toprak kayması olmuş."]),
    Document(doc_id="gunluk.txt", pages=["Rapor tarihi: 17.03.2026\nYoldaki toprak kayması temizlenmedi."]),
    Document(doc_id="yazi.txt", pages=["Tarih: 27.02.2026\nToprak kayması 16.02.2026 günü yolu kapattı."]),
]


def slide(doc_id, quote, start=None, date_quote=None):
    claim = DateClaim(value=start, page=1, quote=date_quote) if start else None
    return mention(doc_id=doc_id, page=1, quote=quote, start=claim, end=None, state="unknown")


REPORT_DAY = slide(
    "gunluk.txt", "Yoldaki toprak kayması temizlenmedi.", date(2026, 3, 17), "Rapor tarihi: 17.03.2026"
)


def test_report_day_is_not_the_start_when_an_older_document_describes_the_event():
    undated = slide("mail.txt", "Geçen hafta yolda toprak kayması olmuş.")
    result = verify(extraction(flood(mentions=[undated, REPORT_DAY])), REPORT_DAY_DOCS)
    assert result.events[0].start_candidates == []
    assert any("önce" in d and "17.03.2026" in d for d in result.events[0].doubts)


def test_report_day_does_not_conflict_with_an_earlier_stated_date():
    stated = slide(
        "yazi.txt", "Toprak kayması 16.02.2026 günü yolu kapattı.", date(2026, 2, 16), "16.02.2026"
    )
    event = verify(extraction(flood(mentions=[stated, REPORT_DAY])), REPORT_DAY_DOCS).events[0]
    assert event.start == date(2026, 2, 16)


def test_report_day_is_the_start_when_nothing_older_mentions_the_event():
    event = verify(extraction(flood(mentions=[REPORT_DAY])), REPORT_DAY_DOCS).events[0]
    assert event.start == date(2026, 3, 17)


def test_stated_dates_are_never_dropped_even_if_they_disagree():
    docs = [
        Document(doc_id="a.txt", pages=["Tarih: 01.03.2026\nToprak kayması 16.02.2026 günü oldu."]),
        Document(doc_id="b.txt", pages=["Tarih: 02.03.2026\nToprak kayması 20.02.2026 günü oldu."]),
    ]
    a = slide("a.txt", "Toprak kayması 16.02.2026 günü oldu.", date(2026, 2, 16), "16.02.2026")
    b = slide("b.txt", "Toprak kayması 20.02.2026 günü oldu.", date(2026, 2, 20), "20.02.2026")
    event = verify(extraction(flood(mentions=[a, b])), docs).events[0]
    assert event.start_candidates == [date(2026, 2, 16), date(2026, 2, 20)]
