"""Streamlit screen. Shows a recorded run; changing the day only re-runs the rules."""

from __future__ import annotations

import html
import json
import os
from datetime import date, datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from sure_bekcisi.draft import render_draft
from sure_bekcisi.ingest import Document, read_folder
from sure_bekcisi.models import Assessment, Condition, ConditionState, Event, Evidence, Status
from sure_bekcisi.pipeline import RunRecord, assess_run, is_draftable, is_urgent
from sure_bekcisi.rules import conditions, fmt
from sure_bekcisi.store import Decision, append_decision, read_decisions, record_spend, spent_usd
from sure_bekcisi.verify import find_quote

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
STATE = Path(os.getenv("STATE_DIR", ROOT / "decisions"))
DECISIONS, SPEND = STATE / "decisions.jsonl", STATE / "spend.jsonl"
MAX_USD = float(os.getenv("MAX_LIVE_USD", "1.00"))
# On a public page visitors must not see each other's names and notes, so nothing is written to disk.
PUBLIC = os.getenv("PUBLIC_DEMO", "false").lower() == "true"
LIVE = os.getenv("ALLOW_LIVE_RUN", "false").lower() == "true"

LABELS = {
    Status.NOTICE_OPEN: ("Bildirim bekleniyor", "red"),
    Status.CONTINUING: ("Olay sürüyor, bildirim yok", "red"),
    Status.NEEDS_REVIEW: ("İnceleme gerekiyor", "orange"),
    Status.NOTICE_EXPIRED: ("Süre dolmuş", "gray"),
    Status.NOTICE_GIVEN: ("Bildirim yapılmış", "green"),
    Status.NOTICE_NOT_REQUIRED: ("20 günlük bildirim aranmıyor", "blue"),
    Status.NOT_QUALIFYING: ("Mücbir sebep değil", "gray"),
}
NO_DEADLINE = {
    Status.NOTICE_NOT_REQUIRED: "Süre talebini yine de takip edin",
    Status.NOT_QUALIFYING: "Bildirim süresi işlemiyor",
}
NO_DATE = {Status.NEEDS_REVIEW: "Hesaplanamadı"}
ICONS = {ConditionState.FOUND: "✅", ConditionState.MISSING: "❌", ConditionState.HUMAN: "👤"}


@st.cache_data
def load_documents() -> dict[str, Document]:
    return {d.doc_id: d for d in read_folder(ROOT / "data" / "project")[0]}


@st.cache_data
def load_recorded() -> RunRecord:
    return RunRecord.model_validate_json(
        (ROOT / "data" / "recorded" / "run.json").read_text(encoding="utf-8")
    )


def days_text(a: Assessment) -> str:
    if a.days_left is None:
        return NO_DEADLINE.get(a.status, "Tarih belirsiz, kontrol edin")
    if a.days_left < 0:
        return f"{-a.days_left} gün geçti"
    return "Bugün son gün" if a.days_left == 0 else f"{a.days_left} gün kaldı"


def show_source(evidence: Evidence, documents: dict[str, Document]) -> None:
    st.markdown(f"**{evidence.doc_id}**, sayfa {evidence.page}")
    page = documents[evidence.doc_id].pages[evidence.page - 1]
    span = find_quote(page, evidence.quote)
    if span is None:  # cannot happen for a verified run on unchanged documents
        st.error("Alıntı belgede bulunamadı. Belge değişmiş olabilir.")
        return
    a, b = span
    body = f"{html.escape(page[:a])}<mark>{html.escape(page[a:b])}</mark>{html.escape(page[b:])}"
    st.html(
        '<div style="white-space:pre-wrap;border:1px solid #d5d9de;border-radius:6px;padding:12px;'
        f'font-size:0.9rem;max-height:320px;overflow:auto">{body}</div>'
    )


def show_conditions(items: list[Condition]) -> None:
    st.markdown("**Şartlar ve eksik belgeler**")
    for c in items:
        st.markdown(f"{ICONS[c.state]} {c.label}: {c.detail}")
    st.caption("Bu liste hakkın kazanıldığını göstermez. 👤 işaretli şartları insan değerlendirir.")


def show_draft(event: Event, a: Assessment, record: RunRecord) -> None:
    st.markdown("**Bildirim taslağı**")
    if not is_draftable(a) or event.id not in record.narratives:
        st.info("Bu durumda taslak hazırlanmaz.")
        return
    narrative = record.narratives[event.id]
    if not narrative.from_model:
        st.warning(f"Model metni kullanılmadı, yerine kaynak alıntılar kondu. {narrative.problem or ''}")
    key = f"{event.id}-{a.as_of}-{record.created_at.isoformat()}"  # a new run needs a new draft
    text = st.text_area(
        "Taslağı düzenleyin", render_draft(event, a, narrative.body), height=460, key=f"draft-{key}"
    )
    reviewer = st.text_input("Kararı veren", key=f"reviewer-{key}", placeholder="Ad veya görev")
    note = st.text_input("Not (isteğe bağlı)", key=f"note-{key}")
    approve, reject, _ = st.columns([1, 1, 3])
    action = None
    if approve.button("Onayla", type="primary", key=f"approve-{key}", disabled=not reviewer.strip()):
        action = "approved"
    if reject.button("Reddet", key=f"reject-{key}", disabled=not reviewer.strip()):
        action = "rejected"
    st.caption("Onay yalnızca kaydedilir. Uygulama hiçbir yere bir şey göndermez.")
    if action:
        decision = Decision(
            decided_at=datetime.now(),
            event_id=event.id,
            event_title=event.title,
            as_of=a.as_of,
            status=a.status,
            action=action,
            reviewer=reviewer.strip(),
            note=note.strip(),
            draft=text,
        )
        st.session_state.setdefault("decisions", []).append(decision)
        if not PUBLIC:
            append_decision(DECISIONS, decision)
        st.success(
            "Taslak onaylandı ve kaydedildi." if action == "approved" else "Taslak reddedildi ve kaydedildi."
        )


def show_event(event: Event, a: Assessment, record: RunRecord, documents: dict[str, Document]) -> None:
    label, color = LABELS[a.status]
    st.subheader(event.title)
    st.markdown(f":{color}-badge[{label}]")
    cells = st.columns(3)
    starts = ", ".join(map(fmt, event.start_candidates)) or "Belgede yok"
    values = [
        ("Olay başlangıcı", starts),
        ("Son bildirim günü", fmt(a.deadline) if a.deadline else NO_DATE.get(a.status, "Yok")),
        ("Durum" if a.days_left is None else "Kalan süre", days_text(a)),
    ]
    for cell, (name, value) in zip(cells, values, strict=True):
        cell.caption(name)
        cell.markdown(f"#### {value}")
    if a.covered_from:
        st.info(f"Bugün bildirilirse en erken {fmt(a.covered_from)} tarihinden itibaren dikkate alınabilir.")
    st.markdown(a.reason)
    st.caption(f"Dayanak: {', '.join(a.basis)}. Kural sürümü: {a.rule_version}")
    for warning in a.warnings:
        st.warning(warning)
    for note in event.notes:
        st.markdown(f"- {note}")

    source, checks = st.columns([3, 2])
    with source:
        st.markdown("**Kaynak cümleler**")
        notices = [n.evidence for n in event.notices if n.evidence]
        names = [f"Kaynak {i}" for i in range(1, len(event.evidence) + 1)] + ["Bildirim"] * len(notices)
        for tab, e in zip(st.tabs(names), event.evidence + notices, strict=True):
            with tab:
                show_source(e, documents)
    with checks:
        items = conditions(event, a)
        if items:
            show_conditions(items)
    show_draft(event, a, record)


def show_trace(record: RunRecord) -> None:
    with st.expander("İz kaydı"):
        for t in record.trace:
            st.markdown(f"- `{t.step}` {t.detail}")
        for issue in record.verified.issues:
            st.markdown(f"- `verify` {issue}")
        # Plain text on purpose: st.dataframe loads pandas and delays the first screen by seconds.
        for c in record.calls:
            cost = "maliyet bilinmiyor" if c.cost_usd is None else f"{c.cost_usd:.3f} USD"
            st.markdown(
                f"- `{c.step}` {c.model}, prompt `{c.prompt_version}`, {c.input_tokens} girdi ve "
                f"{c.output_tokens} çıktı token, {cost}, {c.seconds} sn"
                + ("" if c.ok else f". Hata: {c.error}")
            )


def live_run() -> None:
    """Optional. The folder is fixed and total spending is capped."""
    from sure_bekcisi.llm import from_env
    from sure_bekcisi.pipeline import run_folder

    spent = spent_usd(SPEND)
    st.caption(f"Canlı çalıştırma harcaması: {spent:.2f} / {MAX_USD:.2f} USD")
    if st.button("Ajanı yeniden çalıştır", disabled=spent >= MAX_USD):
        with st.spinner("Belgeler okunuyor, yaklaşık yarım dakika sürer."):
            record = run_folder(ROOT / "data" / "project", from_env(), created_at=datetime.now())
        # An unknown price counts as the whole budget, so the cap can never be bypassed.
        record_spend(
            SPEND, sum(MAX_USD if c.cost_usd is None else c.cost_usd for c in record.calls), datetime.now()
        )
        record.synthetic = True
        st.session_state["record"] = record
        st.rerun()


def main() -> None:
    st.set_page_config(page_title="Süre Bekçisi", page_icon="⏳", layout="wide")
    documents = load_documents()
    record: RunRecord = st.session_state.get("record") or load_recorded()
    expected = json.loads((ROOT / "data" / "project_expected.json").read_text(encoding="utf-8"))
    last_document = date.fromisoformat(expected["last_document_date"])

    st.title("Süre Bekçisi")
    st.markdown(
        "Kamu yapım işlerinde süre uzatımı bildirimini kaçırmamak için belgeleri okur, son günü hesaplar."
    )
    st.caption("Belgeler sentetiktir. Sonuçlar hukuki tavsiye değildir, kararı insan verir.")

    with st.sidebar:
        as_of = st.date_input(
            "Değerlendirme günü",
            date.fromisoformat(expected["as_of"]),
            min_value=last_document,
            format="DD.MM.YYYY",
            help="Son belgenin tarihinden öncesi seçilemez. Gün değişince model çalışmaz, yalnızca kurallar yeniden hesaplanır.",
        )
        st.markdown(f"**{len(record.documents)} belge** okundu")
        st.caption(f"Kayıtlı çalıştırma: {record.created_at:%d.%m.%Y %H:%M}")
        if LIVE:
            live_run()
        decision_list = st.container()

    if record.needs_review_reason:
        st.error(f"Klasör elle incelenmeli. {record.needs_review_reason}")
        return
    for warning in record.ingest_warnings:
        st.warning(warning)

    pairs = assess_run(record, as_of)
    if record.verified.rejected:
        titles = ", ".join(r.title for r in record.verified.rejected)
        st.error(f"Belgede doğrulanamadığı için reddedilen olaylar var, elle kontrol edin: {titles}.")
    if not pairs:
        if not record.verified.rejected:
            st.info("Belgelerde olay bulunamadı.")
        show_trace(record)
        return
    urgent = [(e, a) for e, a in pairs if is_urgent(a)]
    if urgent:
        lines = []
        for e, a in urgent:
            when = (
                a.reason
                if a.status is Status.CONTINUING
                else f"Son gün {fmt(a.deadline)}, {days_text(a).lower()}."
            )
            check = " Tarihler kontrol edilmeli." if a.status is Status.NEEDS_REVIEW else ""
            lines.append(f"**Bildirilmemiş olay: {e.title}.** {when}{check}")
        st.error("\n\n".join(lines))

    listing, detail = st.columns([1, 2], gap="large")
    with listing:
        st.markdown("**Olaylar, en acil olan üstte**")
        by_id = {e.id: (e, a) for e, a in pairs}
        chosen = st.radio(
            "Olay seçin",
            list(by_id),
            format_func=lambda i: by_id[i][0].title,
            captions=[f"{LABELS[a.status][0]}. {days_text(a)}" for _, a in pairs],
            label_visibility="collapsed",
            key="event",  # keeps the selection when a new day changes the order
        )
    with detail:
        show_event(*by_id[chosen], record, documents)

    # Filled last, so a decision made in this run is already listed.
    decisions = st.session_state.get("decisions", []) if PUBLIC else read_decisions(DECISIONS)
    with decision_list:
        if decisions:
            st.markdown("**Kararlar**")
        for d in reversed(decisions[-5:]):
            verb = "onaylandı" if d.action == "approved" else "reddedildi"
            st.caption(f"{d.decided_at:%d.%m %H:%M}: {d.event_title}, {verb} ({d.reviewer})")

    show_trace(record)


main()
