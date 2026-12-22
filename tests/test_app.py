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


def test_first_screen_points_to_the_unreported_flood(app):
    app.run()
    assert not app.exception
    assert "Bildirilmemiş olay" in app.error[0].value
    assert "23.03.2026" in app.error[0].value and "5 gün kaldı" in app.error[0].value
    assert "03.03.2026" in app.text_area[0].value


def test_changing_the_day_updates_the_deadline_without_a_model(app):
    app.run()
    app.date_input[0].set_value(date(2026, 3, 24)).run()
    assert not app.exception
    assert not app.error
    assert any("1 gün geçti" in m.value for m in app.markdown)


def test_every_event_opens(app):
    app.run()
    for event_id in [e.id for e in recorded().verified.events]:
        app.radio[0].set_value(event_id).run()
        assert not app.exception


def test_approval_needs_a_name_and_saves_the_edited_text(app, tmp_path):
    app.run()
    assert next(b for b in app.button if b.label == "Onayla").disabled
    app.text_area[0].set_value("Düzenlenmiş taslak")
    app.text_input[0].set_value("Sözleşme yöneticisi").run()
    press(app, "Onayla")
    [decision] = read_decisions(tmp_path / "decisions.jsonl")
    assert (decision.action, decision.draft) == ("approved", "Düzenlenmiş taslak")


def test_public_demo_writes_nothing_to_disk(app, tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLIC_DEMO", "true")
    app.run()
    app.text_input[0].set_value("Ziyaretçi").run()
    press(app, "Reddet")
    assert list(tmp_path.iterdir()) == []
    assert any("reddedildi (Ziyaretçi)" in c.value for c in app.caption)


def test_live_run_is_hidden_by_default_and_stops_at_the_cap(app, tmp_path, monkeypatch):
    app.run()
    assert not [b for b in app.button if "yeniden" in b.label]
    monkeypatch.setenv("ALLOW_LIVE_RUN", "true")
    monkeypatch.setenv("MAX_LIVE_USD", "0.10")
    record_spend(tmp_path / "spend.jsonl", 0.10, recorded().created_at)
    app.run()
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
    app.run()
    assert not app.exception
    assert "elle kontrol edin" in app.error[0].value
    assert not any("olay bulunamadı" in i.value for i in app.info)


def test_a_new_run_replaces_the_old_draft(app):
    app.run()
    app.text_area[0].set_value("Eski taslak").run()
    record = recorded()
    record.created_at = record.created_at.replace(year=2027)
    app.session_state["record"] = record
    app.run()
    assert "Eski taslak" not in app.text_area[0].value
