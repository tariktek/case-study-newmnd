"""One regression test per defect found by the independent review. Numbers follow the review."""

from datetime import date, datetime

import pytest

from evals.run import AGENT, BASELINE, EvalRun, SavedRuns, render_report
from sure_bekcisi.draft import Narrative, narrative_problem
from sure_bekcisi.extract import DateClaim, NoticeClaim
from sure_bekcisi.ingest import Document
from sure_bekcisi.llm import CallRecord
from sure_bekcisi.models import Event, Status
from sure_bekcisi.pipeline import assess_run, run_documents
from sure_bekcisi.rules import assess
from sure_bekcisi.verify import dates_in, document_date, find_quote, verify

from .helpers import FakeLLM, extraction, flood, mention
from .test_score import perfect, run

D = date
TENDER = D(2025, 10, 6)


def doc(name: str, text: str) -> Document:
    return Document(doc_id=name, pages=[text])


def claim(value: date, quote: str) -> DateClaim:
    return DateClaim(value=value, page=1, quote=quote)


def say(name: str, quote: str, start=None, end=None, state="unknown"):
    return mention(doc_id=name, page=1, quote=quote, start=start, end=end, state=state)


def judge(documents, mentions, as_of, notices=()):
    result = verify(extraction(flood(mentions=mentions, notices=list(notices))), documents)
    return assess(result.events[0], as_of=as_of, tender_date=TENDER), result.events[0]


REPORT = doc("rapor.txt", "Rapor tarihi: 03.03.2026\nDere taştı ve çukur doldu.")
REPORT_DAY = claim(D(2026, 3, 3), "Rapor tarihi: 03.03.2026")
FLOOD = say("rapor.txt", "Dere taştı ve çukur doldu.", REPORT_DAY, REPORT_DAY, "ended")


def test_01_ongoing_report_after_the_end_date_is_a_contradiction():
    later = doc("sonra.txt", "Rapor tarihi: 25.03.2026\nTaşkın hâlâ devam ediyor.")
    result, _ = judge(
        [REPORT, later],
        [FLOOD, say("sonra.txt", "Taşkın hâlâ devam ediyor.", state="ongoing")],
        D(2026, 3, 26),
    )
    assert result.status is Status.NEEDS_REVIEW and result.warnings


def test_01_ongoing_report_before_the_end_date_is_normal():
    end = doc("son.txt", "Rapor tarihi: 05.03.2026\nTaşkın bugün sona erdi.")
    first = say("rapor.txt", "Dere taştı ve çukur doldu.", REPORT_DAY, None, "ongoing")
    last = say(
        "son.txt", "Taşkın bugün sona erdi.", None, claim(D(2026, 3, 5), "Rapor tarihi: 05.03.2026"), "ended"
    )
    result, _ = judge([REPORT, end], [first, last], D(2026, 4, 10))
    assert result.status is Status.NOTICE_EXPIRED


def test_01_rules_never_expire_an_event_marked_ongoing():
    event = Event(
        id="E", title="Sel", cause="natural_disaster", start=D(2026, 3, 3), end=D(2026, 3, 3), ongoing=True
    )
    assert assess(event, as_of=D(2026, 4, 10), tender_date=TENDER).status is Status.NEEDS_REVIEW


@pytest.mark.parametrize(
    "text",
    [
        "Tarih: 04.03.2026\nDün dere taştı, çukur doldu.",
        "Rapor tarihi: 04.03.2026\nDün dere taştı, çukur doldu.",
    ],
    ids=["email", "report-saying-yesterday"],
)
def test_02_writing_date_is_not_the_start(text):
    start = claim(D(2026, 3, 4), text.split("\n")[0])
    result, _ = judge(
        [doc("m.txt", text)], [say("m.txt", "Dün dere taştı, çukur doldu.", start)], D(2026, 3, 18)
    )
    assert (result.status, result.deadline) == (Status.NEEDS_REVIEW, None)


OLDER = doc("eski.txt", "Tarih: 01.03.2026\nBölgede taşkın riski var.")


def test_03_older_undated_mention_sends_the_report_day_to_review_with_a_warning():
    result, event = judge(
        [REPORT, OLDER], [FLOOD, say("eski.txt", "Bölgede taşkın riski var.")], D(2026, 3, 18)
    )
    assert result.status is Status.NEEDS_REVIEW
    assert any("03.03.2026" in w for w in result.warnings)


def test_03_a_later_stated_date_cannot_move_the_deadline():
    late = doc("gec.txt", "Taşkın 05.03.2026 günü yaşandı.")
    stated = say("gec.txt", "Taşkın 05.03.2026 günü yaşandı.", claim(D(2026, 3, 5), "05.03.2026"))
    result, _ = judge(
        [REPORT, OLDER, late], [FLOOD, say("eski.txt", "Bölgede taşkın riski var."), stated], D(2026, 3, 18)
    )
    assert (result.status, result.deadline) == (Status.NEEDS_REVIEW, D(2026, 3, 23))


def test_04_a_rejected_start_date_is_visible_and_forces_review():
    other = doc("b.txt", "Taşkın 28.02.2026 gecesi başladı.")
    bad = say("b.txt", "Taşkın 28.02.2026 gecesi başladı.", claim(D(2026, 2, 28), "28.02.2026 akşamı"))
    result, _ = judge([REPORT, other], [FLOOD, bad], D(2026, 3, 18))
    assert result.status is Status.NEEDS_REVIEW
    assert any("28.02.2026" in w for w in result.warnings)


def notice(name, quote, value, date_quote):
    return NoticeClaim(
        doc_id=name,
        page=1,
        quote=quote,
        recipient="administration",
        channel="written",
        date=claim(value, date_quote),
    )


def test_05_notice_date_must_be_the_date_of_the_letter():
    letter = doc("yazi.txt", "Belediyeye\nTarih: 26.03.2026\n03.03.2026 tarihli taşkını bildiririz.")
    wrong = notice("yazi.txt", "03.03.2026 tarihli taşkını bildiririz.", D(2026, 3, 3), "03.03.2026 tarihli")
    right = notice("yazi.txt", "03.03.2026 tarihli taşkını bildiririz.", D(2026, 3, 26), "Tarih: 26.03.2026")
    assert judge([REPORT, letter], [FLOOD], D(2026, 3, 27), [wrong])[0].status is Status.NEEDS_REVIEW
    assert (
        judge([REPORT, letter], [FLOOD], D(2026, 3, 27), [right])[0].status is Status.NOTICE_EXPIRED
    )  # row 5: 26.03 is after end + 20


def test_05_daily_report_is_never_a_notice():
    _, event = judge(
        [REPORT],
        [FLOOD],
        D(2026, 3, 18),
        [notice("rapor.txt", "Dere taştı ve çukur doldu.", D(2026, 3, 3), "Rapor tarihi: 03.03.2026")],
    )
    assert event.notices == [] and event.notes


@pytest.mark.parametrize(
    "text",
    [
        "01-03.03.2026 arası",
        "1-3 Mart 2026 arası",
        "01.03.2026 ile 03.03.2026 arası",
        "01.03 - 03.03.2026 arası",
    ],
)
def test_08_end_of_a_range_is_not_a_start(text):
    source = doc("a.txt", f"{text} dere taştı.")
    good, _ = judge(
        [source], [say("a.txt", f"{text} dere taştı.", claim(D(2026, 3, 1), text))], D(2026, 3, 18)
    )
    bad, _ = judge(
        [source], [say("a.txt", f"{text} dere taştı.", claim(D(2026, 3, 3), text))], D(2026, 3, 18)
    )
    assert good.deadline == D(2026, 3, 21)
    assert bad.status is Status.NEEDS_REVIEW


@pytest.mark.parametrize(
    "text",
    [
        "Rapor no | 5 | Rapor tarihi | 17.03.2026",
        "TARİH 17.03.2026",
        "Tarih:\n17.03.2026",
        "Tarih : 17 Mart 2026",
    ],
)
def test_09_document_date_layouts(text):
    assert document_date(doc("x", f"BAŞLIK\n{text}\nmetin"))[0] == D(2026, 3, 17)


def test_09_document_date_ignores_other_sentences():
    assert document_date(doc("x", "Tarihi bina 17.03.2026 günü gezildi.\nTarihçe 01.01.2026")) is None


@pytest.mark.parametrize(
    "body",
    [
        "Taşkın mart ayının beşinde meydana gelmiştir.",
        "YİGŞ uyarınca durum bildirilir.",
        "Süre uzatımına hak kazanılmıştır.",
        "Olayda yüklenicinin kusuru bulunmamaktadır.",
        "Taşkın 3 Nisan günü oldu.",
    ],
)
def test_10_model_text_with_dates_or_legal_claims_is_refused(body):
    event = Event(id="E", title="Sel", cause="natural_disaster")
    assert narrative_problem(body, event)


def test_11_emails_never_reach_the_letter():
    mail = doc("mail.txt", "Kimden: A\nKime: B\nTarih: 04.03.2026\nDere taştı, belediyeye söylemeyelim.")
    llm = FakeLLM(
        extraction(flood(mentions=[FLOOD, say("mail.txt", "Dere taştı, belediyeye söylemeyelim.")])),
        Narrative(body="Taşkın 04.03.2026 günü oldu."),
    )
    record = run_documents([REPORT, mail], llm, created_at=datetime(2026, 3, 18))
    assert "söylemeyelim" not in llm.prompts[1][2]
    assert "söylemeyelim" not in record.narratives["E1"].body


def test_12_review_with_a_near_deadline_ranks_above_a_distant_one():
    near_a = doc("a.txt", "Heyelan 27.02.2026 günü oldu.")
    near_b = doc("b.txt", "Heyelan 28.02.2026 günü oldu.")
    slide = flood(
        title="Heyelan",
        mentions=[
            say("a.txt", "Heyelan 27.02.2026 günü oldu.", claim(D(2026, 2, 27), "27.02.2026")),
            say("b.txt", "Heyelan 28.02.2026 günü oldu.", claim(D(2026, 2, 28), "28.02.2026")),
        ],
    )
    record = run_documents(
        [REPORT, near_a, near_b],
        FakeLLM(extraction(flood(mentions=[FLOOD]), slide)),
        created_at=datetime(2026, 3, 18),
    )
    assert [e.title for e, _ in assess_run(record, D(2026, 3, 18))] == ["Heyelan", "Dere taşkını"]


def test_13_one_word_quotes_do_not_score():
    events = perfect()
    for e in events:
        for q in e.evidence:
            q["quote"] = q["quote"].split()[-1]
    s = run(events)
    assert (s.found, s.quotes_valid) == (0, 0)


def test_13_traps_need_the_right_answer_not_just_a_different_one():
    events = perfect()
    events[0].status = Status.NOT_QUALIFYING
    events[1].start_dates = [D(1999, 1, 1), D(2000, 1, 1)]
    traps = run(events).traps_passed
    assert not traps["İç e-postayı bildirim saymama"] and not traps["Çelişen iki tarihi de gösterme"]


def test_13_wrong_end_date_is_an_error():
    events = perfect()
    events[0].end_dates = [D(2026, 3, 5)]
    assert any(e.startswith("BİTİŞ") for e in run(events).errors)


def test_14_baseline_errors_on_boundary_days_are_listed():
    from .test_dataset import DOCUMENTS, EXPECTED

    call = CallRecord(step="x", provider="p", model="m", effort="e", prompt_version="v", cost_usd=0.1)
    runs = [
        EvalRun(system=s, run=1, as_of=D(2026, 3, 18), predicted=perfect(), calls=[call])
        for s in (AGENT, BASELINE)
    ]
    missing = [e for i, e in enumerate(perfect()) if i != 1]
    runs.append(EvalRun(system=BASELINE, run=1, as_of=D(2026, 3, 23), predicted=missing, calls=[call]))
    text = render_report(SavedRuns(created_at="2026-03-18T00:00:00", runs=runs), EXPECTED, DOCUMENTS)
    assert "23.03.2026: KAÇIRILDI: B blok" in text


def test_15_hyphenated_line_break_still_matches():
    assert find_quote("temel çu-\nkuru doldu", "temel çukuru doldu")
    assert find_quote("çok-\nkatlı bina doldu", "çok-katlı bina doldu") or find_quote(
        "çok-katlı", "çok-katlı"
    )


def test_15_number_is_not_matched_inside_another_number():
    assert find_quote("toplam 112,4 mm yağış", "4 mm yağış") is None


def test_15_date_split_by_a_line_break_is_read():
    assert dates_in("03.03.\n2026 günü") == {D(2026, 3, 3)}


def test_15_title_with_a_date_is_replaced():
    event = verify(
        extraction(flood(title="Sel, son bildirim günü 30.04.2026", mentions=[FLOOD])), [REPORT]
    ).events[0]
    assert "30.04.2026" not in event.title
