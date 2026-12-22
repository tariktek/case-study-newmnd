from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from sure_bekcisi.ingest import read_folder
from sure_bekcisi.pipeline import RunRecord
from sure_bekcisi.store import read_decisions, record_spend
from sure_bekcisi.verify import verify

ROOT = Path(__file__).parents[1]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    monkeypatch.setenv("ALLOW_LIVE_RUN", "false")
    monkeypatch.setenv("PUBLIC_DEMO", "false")
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)


def press(app, label):
    next(b for b in app.button if b.label == label).click()
    return app.run()


def details(app):
    app.session_state["view"] = "details"
    return app.run()


def test_story_leads_from_the_problem_to_the_flood_and_its_letter(app):
    app.run()
    assert not app.exception
    assert "20 gün" in app.title[0].value and "23.03.2026" not in str([m.value for m in app.markdown])
    press(app, "Belgeleri tara")
    assert not app.exception
    assert "5 gün kaldı" in app.get("html")[0].proto.body
    assert any("23.03.2026" in m.value for m in app.markdown)
    press(app, "Yazıyı hazırla")
    assert not app.exception
    assert "03.03.2026" in app.text_area[0].value


def test_every_document_can_be_read_before_the_scan(app):
    app.run()
    for name in recorded().documents:
        app.pills(key="read").set_value(name).run()
        assert not app.exception and app.get("html")


def test_story_says_so_when_nothing_is_urgent(app):
    details(app)
    app.date_input[0].set_value(date(2026, 3, 24)).run()
    press(app, "Hikâyeye dön")
    assert not app.exception
    assert "acil bir olay yok" in app.title[0].value
    assert not [b for b in app.button if b.label == "Yazıyı hazırla"]


def test_edits_survive_moving_between_views(app):
    app.session_state["view"] = "letter"
    app.run()
    app.text_area[0].set_value("Elle yazdım").run()
    press(app, "Bulguya dön")
    press(app, "Yazıyı hazırla")
    assert app.text_area[0].value == "Elle yazdım"


def test_changing_the_day_updates_the_deadline_without_a_model(app):
    details(app)
    app.date_input[0].set_value(date(2026, 3, 24)).run()
    assert not app.exception
    assert app.metric[0].value == "1 gün geçti"


def test_every_event_opens(app):
    details(app)
    for event_id in [e.id for e in recorded().verified.events]:
        app.radio(key="event").set_value(event_id).run()
        assert not app.exception


def test_approval_needs_a_name_and_saves_the_edited_text(app, tmp_path):
    details(app)
    assert next(b for b in app.button if b.label == "Onayla").disabled
    app.text_area[0].set_value("Düzenlenmiş taslak")
    app.text_input[0].set_value("Sözleşme yöneticisi").run()
    press(app, "Onayla")
    [decision] = read_decisions(tmp_path / "decisions.jsonl")
    assert (decision.action, decision.draft) == ("approved", "Düzenlenmiş taslak")


def test_public_demo_writes_nothing_to_disk(app, tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLIC_DEMO", "true")
    details(app)
    app.text_input[0].set_value("Ziyaretçi").run()
    press(app, "Reddet")
    assert list(tmp_path.iterdir()) == []
    assert any("reddedildi (Ziyaretçi)" in c.value for c in app.caption)


def test_live_run_is_hidden_by_default_and_stops_at_the_cap(app, tmp_path, monkeypatch):
    details(app)
    assert not [b for b in app.button if "yeniden" in b.label]
    monkeypatch.setenv("ALLOW_LIVE_RUN", "true")
    monkeypatch.setenv("MAX_LIVE_USD", "0.10")
    record_spend(tmp_path / "spend.jsonl", 0.10, recorded().created_at)
    details(app)
    assert next(b for b in app.button if "yeniden" in b.label).disabled


def recorded() -> RunRecord:
    return RunRecord.model_validate_json(
        (ROOT / "data" / "recorded" / "run.json").read_text(encoding="utf-8")
    )


def test_recorded_run_is_a_real_verified_run_of_these_documents():
    record = recorded()
    assert record.synthetic and record.calls
    assert verify(record.extraction, read_folder(ROOT / "data" / "project")[0]) == record.verified


def test_rejected_claims_are_shown_even_when_no_event_survives(app):
    record = recorded()
    broken = record.extraction.model_copy(deep=True)
    for event in broken.events:
        for m in event.mentions:
            m.quote += " uydurma"
    record.verified = verify(broken, read_folder(ROOT / "data" / "project")[0])
    app.session_state["record"] = record
    details(app)
    assert not app.exception
    assert "elle kontrol edin" in app.error[0].value
    assert not any("olay bulunamadı" in i.value for i in app.info)


def test_a_new_run_replaces_the_old_draft(app):
    details(app)
    app.text_area[0].set_value("Eski taslak").run()
    record = recorded()
    record.created_at = record.created_at.replace(year=2027)
    app.session_state["record"] = record
    details(app)
    assert "Eski taslak" not in app.text_area[0].value
