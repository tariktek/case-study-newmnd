"""Streamlit screen. Tells the case in three steps; everything else is in the details view.

Shows a recorded run. Changing the day only re-runs the rules.
"""

from __future__ import annotations

import html
import json
import os
from datetime import date, datetime, timedelta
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
    Status.NOTICE_OPEN: ("Bildirim bekleniyor", "red", ":material/notification_important:"),
    Status.CONTINUING: ("Olay sürüyor, bildirim yok", "red", ":material/notification_important:"),
    Status.NEEDS_REVIEW: ("İnceleme gerekiyor", "orange", ":material/help:"),
    Status.NOTICE_EXPIRED: ("Süre dolmuş", "gray", ":material/event_busy:"),
    Status.NOTICE_GIVEN: ("Bildirim yapılmış", "green", ":material/check_circle:"),
    Status.NOTICE_NOT_REQUIRED: ("20 günlük bildirim aranmıyor", "blue", ":material/info:"),
    Status.NOT_QUALIFYING: ("Mücbir sebep değil", "gray", ":material/block:"),
}
PLAIN = {
    Status.NOTICE_OPEN: "Ek süre istemek için idareye, yani işi yaptıran kuruma yazı yazılmalı. Henüz yazılmamış.",
    Status.CONTINUING: "Olay bitmedi ve yazı yok. Yazı geciktikçe olayın ilk günleri hesaba katılmayabilir.",
    Status.NEEDS_REVIEW: "Ajan belgelerden emin olamadı. Tahmin etmiyor, kararı size bırakıyor.",
    Status.NOTICE_EXPIRED: "20 günlük süre geçmiş. Bundan sonra yazılan yazı dikkate alınmayabilir.",
    Status.NOTICE_GIVEN: "İdareye yazı yazılmış. Bu, ek sürenin kabul edildiği anlamına gelmez.",
    Status.NOTICE_NOT_REQUIRED: "Gecikme, işi yaptıran kurumdan kaynaklanıyor. 20 gün şartı yok, ek süre yine de istenebilir.",
    Status.NOT_QUALIFYING: "Mücbir sebep, sel veya grev gibi elde olmayan büyük olaydır. Bu olay o gruba girmiyor.",
}
NO_DEADLINE = {
    Status.NOTICE_NOT_REQUIRED: "Süre talebini yine de takip edin",
    Status.NOT_QUALIFYING: "Bildirim süresi işlemiyor",
}
NO_DATE = {Status.NEEDS_REVIEW: "Hesaplanamadı"}
ICONS = {
    ConditionState.FOUND: ":green[:material/check_circle:]",
    ConditionState.MISSING: ":red[:material/cancel:]",
    ConditionState.HUMAN: ":orange[:material/person_search:]",
}
REAL_CASE = (
    "https://webdosya.csb.gov.tr/db/yfk/icerikler/"
    "asiri-kar-yagisi-sebebe---le-sure-ver-l-p-ver-lemeyeceg--20241007150006.pdf"
)
PAPER = (
    '<div style="white-space:pre-wrap;background:#FBFCFE;border:1px solid #D3DDE7;border-radius:8px;'
    'padding:20px 24px;line-height:1.6;max-height:420px;overflow:auto">{}</div>'
)
WEEKDAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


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


def event_label(event: Event, a: Assessment) -> str:
    _, color, icon = LABELS[a.status]
    return f":{color}[{icon}] **{event.title}**"


def day_strip(start: date, deadline: date, as_of: date) -> str:
    """One cell per day from the event to the deadline. Draws dates that rules.py computed, decides nothing."""
    cells = []
    for offset in range((deadline - start).days + 1):
        day = start + timedelta(days=offset)
        tag, look = "", "background:#fff;color:#14263A;border-color:#AFC0D1"
        if day < as_of:
            look = "background:#DCE5EE;color:#4A5B6D;border-color:#DCE5EE"
        if day == start:
            tag = "Olay"
        if day == as_of:
            tag, look = "Bugün", "background:#10273F;color:#fff;border-color:#10273F"
        if day == deadline:
            tag = "Son gün"
            look = "background:#C8321F;color:#fff;border-color:#C8321F"
        cells.append(
            '<div style="text-align:center">'
            f'<div style="font-size:12px;font-weight:700;height:18px;white-space:nowrap">{tag}</div>'
            f'<div style="border:1px solid;border-radius:6px;padding:6px 0;{look}">'
            f'<div style="font-size:17px;font-weight:700;line-height:1.2">{day.day}</div>'
            f'<div style="font-size:11px">{WEEKDAYS[day.weekday()]}</div></div></div>'
        )
    label = f"Olay {fmt(start)}, değerlendirme günü {fmt(as_of)}, son bildirim günü {fmt(deadline)}"
    return f'<div role="img" aria-label="{label}" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(36px,1fr));gap:4px">{"".join(cells)}</div>'


def show_source(evidence: Evidence, documents: dict[str, Document]) -> None:
    page = documents[evidence.doc_id].pages[evidence.page - 1]
    span = find_quote(page, evidence.quote)
    if span is None:  # cannot happen for a verified run on unchanged documents
        st.error("Alıntı belgede bulunamadı. Belge değişmiş olabilir.")
        return
    a, b = span
    mark = '<mark style="background:#FFE27A;color:inherit;padding:2px 0">'
    body = f"{html.escape(page[:a])}{mark}{html.escape(page[a:b])}</mark>{html.escape(page[b:])}"
    st.html(PAPER.format(body))


def show_sources(event: Event, documents: dict[str, Document]) -> None:
    sources = [("", e) for e in event.evidence]
    sources += [("Bildirim. ", n.evidence) for n in event.notices if n.evidence]
    names, page = st.columns([2, 3], gap="medium")
    with names:
        chosen = st.radio(
            "Kaynak belge",
            range(len(sources)),
            format_func=lambda i: sources[i][1].doc_id.replace("_", "\\_"),
            captions=[f"{prefix}Sayfa {e.page}" for prefix, e in sources],
            key=f"source-{event.id}",
        )
    with page:
        st.caption("Ajanın dayandığı cümle sarı ile işaretli.")
        show_source(sources[chosen][1], documents)


def show_conditions(items: list[Condition], notes: list[str]) -> None:
    if not items:
        st.markdown("Bu durumda bildirim şartları aranmaz.")
    for c in items:
        st.markdown(f"{ICONS[c.state]} **{c.label}**  \n{c.detail}")
    if items:
        st.caption(
            "Bu liste hakkın kazanıldığını göstermez. :material/person_search: işaretli şartları insan değerlendirir."
        )
    if notes:
        st.markdown("**Bildirim kaydıyla ilgili notlar**")
        st.markdown("\n".join(f"- {n}" for n in notes))


def show_draft(event: Event, a: Assessment, record: RunRecord) -> None:
    if not is_draftable(a) or event.id not in record.narratives:
        st.info("Bu durumda taslak hazırlanmaz.")
        return
    narrative = record.narratives[event.id]
    if not narrative.from_model:
        st.warning(f"Model metni kullanılmadı, yerine kaynak alıntılar kondu. {narrative.problem or ''}")
    key = f"{event.id}-{a.as_of}-{record.created_at.isoformat()}"  # a new run needs a new draft
    st.session_state.setdefault(f"draft-{key}", render_draft(event, a, narrative.body))
    text = st.text_area("Taslağı düzenleyin", height=440, key=f"draft-{key}")
    who, why = st.columns(2)
    reviewer = who.text_input("Kararı veren", key=f"reviewer-{key}", placeholder="Ad veya görev")
    note = why.text_input("Not (isteğe bağlı)", key=f"note-{key}")
    ready = bool(reviewer.strip())
    action = None
    with st.container(horizontal=True):
        if st.button(
            "Onayla", type="primary", icon=":material/check:", key=f"approve-{key}", disabled=not ready
        ):
            action = "approved"
        if st.button("Reddet", icon=":material/close:", key=f"reject-{key}", disabled=not ready):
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
    label, color, icon = LABELS[a.status]
    st.badge(label, icon=icon, color=color)
    st.header(event.title, anchor=False)
    st.markdown(PLAIN[a.status])

    starts = " / ".join(map(fmt, event.start_candidates)) or "Belgede yok"
    cells = st.columns(3 if a.days_left is not None else [1, 2])  # two conflicting dates need room
    if a.days_left is not None:
        cells[0].metric("Kalan süre", days_text(a), border=True)
        cells[1].metric("Son bildirim günü", fmt(a.deadline), border=True)
        cells[2].metric("Olay başlangıcı", starts, border=True)
    else:
        cells[0].metric("Son bildirim günü", NO_DATE.get(a.status, "Yok"), border=True)
        cells[1].metric("Olay başlangıcı", starts, border=True)
    if event.start and a.deadline:
        st.html(day_strip(event.start, a.deadline, a.as_of))

    st.markdown(a.reason if a.days_left is not None else f"{a.reason} **{days_text(a)}.**")
    if a.covered_from:
        st.info(f"Bugün bildirilirse en erken {fmt(a.covered_from)} tarihinden itibaren dikkate alınabilir.")
    for warning in a.warnings:
        st.warning(warning, icon=":material/warning:")
    st.caption(f"Dayanak: {', '.join(a.basis)}. Kural sürümü: {a.rule_version}")

    items = conditions(event, a)
    sources, checks, draft = st.tabs(
        [
            ":material/find_in_page: Kaynak cümleler",
            ":material/checklist: Şartlar ve eksikler",
            ":material/edit_document: Bildirim taslağı",
        ]
    )
    with sources:
        show_sources(event, documents)
    with checks:
        show_conditions(items, event.notes)
    with draft:
        show_draft(event, a, record)


def show_trace(record: RunRecord) -> None:
    with st.expander("İz kaydı: ajan ne yaptı, kaça mal oldu", icon=":material/history:"):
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
        st.session_state.pop("event", None)
        st.rerun()


def go(view: str) -> None:
    st.session_state["view"] = view


def show_steps(current: str) -> None:
    names = {"problem": "1. Sorun", "finding": "2. Bulgu", "letter": "3. Yazı"}
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.markdown(":material/hourglass_top: **Süre Bekçisi**", width="content")
        steps = [f":blue-badge[**{n}**]" if v == current else f":gray[{n}]" for v, n in names.items()]
        st.markdown(" &nbsp; ".join(steps), width="content")


def show_problem(record: RunRecord, documents: dict[str, Document]) -> None:
    st.title("Sel oldu, iş durdu. 20 gün içinde yazı yazılmazsa ek süre hakkı kaybedilebilir.", anchor=False)
    st.markdown(
        "Bir müteahhit, devlet için ilçe kütüphanesi yapıyor. İş geciktiği için ek süre isteyecek. Bunun için "
        "olayı idareye, yani işi yaptıran kuruma, **20 gün içinde yazıyla bildirmesi** gerekiyor. "
        "Bildirmezse gecikme cezası ödeyebilir."
    )
    st.markdown(
        f"Olay, şantiyenin {len(record.documents)} belgesinin arasında geçiyor. İdareye henüz yazı yazılmamış."
    )
    st.button(
        "Belgeleri tara",
        type="primary",
        size="large",
        icon=":material/search:",
        on_click=go,
        args=["finding"],
    )
    st.caption(f"Ajanın {record.created_at:%d.%m.%Y} tarihli gerçek çalıştırmasının kaydı gösterilir.")

    with st.container(border=True):
        st.markdown(
            "**Bu gerçekten yaşanıyor.** 2021'de bir yüklenici, bir ay süren kar yağışı için ek süre istedi. "
            "Yüksek Fen Kurulu talebi uygun bulmadı, çünkü 20 gün içinde yazılı bildirim yapılmamıştı. "
            f"[2021/137 sayılı görüş]({REAL_CASE})"
        )

    st.subheader("Önce kendiniz bulmak ister misiniz?", anchor=False)
    chosen = st.pills("Okumak için bir belge seçin", list(documents), key="read")
    if chosen:
        text = "\n\n".join(documents[chosen].pages)
        st.html(PAPER.format(html.escape(text)))


def show_finding(
    pairs: list[tuple[Event, Assessment]], record: RunRecord, documents: dict[str, Document]
) -> None:
    urgent = [(e, a) for e, a in pairs if is_urgent(a)]
    if not urgent:
        st.title("Bildirim bekleyen acil bir olay yok.", anchor=False)
        st.markdown("Süresi dolmuş veya incelenmesi gereken olaylar olabilir. Ayrıntılara bakın.")
    else:
        event, a = urgent[0]
        st.html(
            '<div style="font-size:64px;font-weight:800;line-height:1.1;letter-spacing:-0.02em;color:#C8321F">'
            f"{html.escape(days_text(a))}</div>"
        )
        st.header(event.title, anchor=False)
        st.markdown(f"{PLAIN[a.status]} Son gün **{fmt(a.deadline)}**.")
        if event.start and a.deadline:
            st.html(day_strip(event.start, a.deadline, a.as_of))
        if a.covered_from:
            st.info(
                f"Bugün bildirilirse en erken {fmt(a.covered_from)} tarihinden itibaren dikkate alınabilir."
            )

        first = event.evidence[0]
        st.subheader("Ajan bunu nerede buldu?", anchor=False)
        st.html(
            '<div style="background:#FFF6D6;border-radius:8px;padding:16px 20px;font-size:18px;line-height:1.5">'
            f"“{html.escape(first.quote)}”</div>"
        )
        with st.expander(f"{first.doc_id}, sayfa {first.page}", icon=":material/description:"):
            show_source(first, documents)
        for warning in a.warnings:
            st.warning(warning, icon=":material/warning:")
        for other, b in urgent[1:]:
            st.error(f"**Bir acil olay daha var: {other.title}.** {days_text(b)}.")

    with st.container(horizontal=True):
        if urgent and is_draftable(urgent[0][1]) and urgent[0][0].id in record.narratives:
            st.button(
                "Yazıyı hazırla",
                type="primary",
                icon=":material/edit_document:",
                on_click=go,
                args=["letter"],
            )
        rest = len(pairs) - bool(urgent)
        st.button(
            f"Diğer {rest} olay ve ayrıntılar" if rest else "Ayrıntılar",
            icon=":material/list:",
            on_click=go,
            args=["details"],
        )
        st.button("Başa dön", type="tertiary", on_click=go, args=["problem"])
    if pairs:
        st.caption(
            f"Bu örnekte bugün {fmt(pairs[0][1].as_of)} kabul edildi. Günü ayrıntılarda değiştirebilirsiniz."
        )


def show_letter(pairs: list[tuple[Event, Assessment]], record: RunRecord) -> None:
    event, a = next((e, a) for e, a in pairs if is_urgent(a))
    st.title("İdareye gidecek taslak hazır. Son söz sizde.", anchor=False)
    st.markdown(
        f"**{event.title}** için son gün **{fmt(a.deadline)}**. Son günü kod hesapladı, olay anlatımını yapay zekâ "
        "yazdı. Köşeli parantezli yerleri doldurun."
    )
    show_draft(event, a, record)
    with st.container(horizontal=True):
        st.button("Bulguya dön", type="tertiary", icon=":material/arrow_back:", on_click=go, args=["finding"])
        st.button("Tüm ayrıntılar", type="tertiary", icon=":material/list:", on_click=go, args=["details"])


def show_problems(record: RunRecord) -> None:
    for warning in record.ingest_warnings:
        st.warning(warning)
    if record.verified.rejected:
        titles = ", ".join(r.title for r in record.verified.rejected)
        st.error(f"Belgede doğrulanamadığı için reddedilen olaylar var, elle kontrol edin: {titles}.")


def show_details(record: RunRecord, documents: dict[str, Document], last_document: date) -> None:
    with st.sidebar:
        st.title("Süre Bekçisi", icon=":material/hourglass_top:", anchor=False)
        st.button("Hikâyeye dön", icon=":material/arrow_back:", on_click=go, args=["finding"])
        as_of = st.date_input(
            "Bugün hangi gün olsun?",
            min_value=last_document,
            format="DD.MM.YYYY",
            key="as_of",
            help="Son belgenin tarihinden öncesi seçilemez. Gün değişince model çalışmaz, yalnızca kurallar yeniden hesaplanır.",
        )
        event_list = st.container()
        decision_list = st.container()
        st.caption(
            f"{len(record.documents)} belge okundu. Kayıtlı çalıştırma: {record.created_at:%d.%m.%Y %H:%M}"
        )
        if LIVE:
            live_run()

    show_problems(record)
    pairs = assess_run(record, as_of)
    if not pairs:
        if not record.verified.rejected:
            st.info("Belgelerde olay bulunamadı.")
        show_trace(record)
        return

    by_id = {e.id: (e, a) for e, a in pairs}
    with event_list:
        chosen = st.radio(
            "Olaylar, en acil olan üstte",
            list(by_id),
            format_func=lambda i: event_label(*by_id[i]),
            captions=[f"{LABELS[a.status][0]}. {days_text(a)}" for _, a in pairs],
            key="event",  # keeps the selection when a new day changes the order
        )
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


def main() -> None:
    st.set_page_config(
        page_title="Süre Bekçisi",
        page_icon=":material/hourglass_top:",
        layout="wide",
        initial_sidebar_state=360,
    )
    documents = load_documents()
    record: RunRecord = st.session_state.get("record") or load_recorded()
    expected = json.loads((ROOT / "data" / "project_expected.json").read_text(encoding="utf-8"))

    # Streamlit forgets a widget that is not on the current view, so edits and choices are kept by hand.
    for key in list(st.session_state):
        if str(key).startswith(("as_of", "event", "draft-", "reviewer-", "note-")):
            st.session_state[key] = st.session_state[key]
    st.session_state.setdefault("as_of", date.fromisoformat(expected["as_of"]))
    view = st.session_state.get("view", "problem")

    if record.needs_review_reason:
        st.error(f"Klasör elle incelenmeli. {record.needs_review_reason}")
        show_trace(record)
        return
    if view == "details":
        show_details(record, documents, date.fromisoformat(expected["last_document_date"]))
    else:
        with st.container(horizontal_alignment="center"), st.container(width=880):
            show_steps(view)
            if view == "problem":
                show_problem(record, documents)
            else:
                show_problems(record)
                pairs = assess_run(record, st.session_state["as_of"])
                if view == "finding":
                    show_finding(pairs, record, documents)
                else:
                    show_letter(pairs, record)
    st.caption(
        "Belgeler sentetiktir. Sonuçlar hukuki tavsiye değildir, kararı insan verir.", text_alignment="center"
    )


main()
