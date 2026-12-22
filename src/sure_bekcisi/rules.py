"""Deadline rules for YİGŞ article 29. Pure functions: no LLM, no I/O, no clock.

Row numbers refer to the status table in CLAUDE.md. The first matching row wins.
"""

from __future__ import annotations

from datetime import date, timedelta

from .models import (
    FORCE_MAJEURE,
    NON_QUALIFYING,
    Assessment,
    Cause,
    Condition,
    ConditionState,
    Event,
    RuleVersion,
    Status,
)

NOTICE_DAYS = 20
AMENDMENT_DATE = date(2025, 9, 1)

HOLIDAY_WARNING = "Son günün resmî tatile veya hafta sonuna denk gelmesi hesaba katılmadı."


def fmt(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def select_rule_version(tender_date: date | None) -> tuple[RuleVersion, list[str]]:
    """The tender announcement date selects the text (Provisional article 34). Uncertainty is never silent."""
    if tender_date is None:
        return RuleVersion.CURRENT, [
            "İhale ilan tarihi bulunamadı. 01.09.2025 sonrası şartname metni varsayıldı, sözleşme ekinden kontrol edin."
        ]
    if tender_date < AMENDMENT_DATE:
        return RuleVersion.PRE_2025_09, [
            f"İhale {fmt(tender_date)} tarihinde ilan edildiği için 8. fıkranın eski metni esas alındı. "
            "Bu hukuki bir yorumdur, sözleşme ekindeki şartname metninden kontrol edin."
        ]
    return RuleVersion.CURRENT, []


def assess(event: Event, *, as_of: date, tender_date: date | None) -> Assessment:
    window = timedelta(days=NOTICE_DAYS)
    version, warnings = select_rule_version(tender_date)

    starts = sorted(set(event.start_candidates) | ({event.start} if event.start else set()))
    ends = sorted(set(event.end_candidates) | ({event.end} if event.end else set()))
    start = starts[0] if len(starts) == 1 else None
    end = ends[-1] if len(ends) == 1 else None
    if len(starts) > 1:
        warnings.append("Belgelerde farklı başlangıç tarihleri var: " + ", ".join(map(fmt, starts)) + ".")
    if len(ends) > 1:
        warnings.append("Belgelerde farklı bitiş tarihleri var: " + ", ".join(map(fmt, ends)) + ".")

    warnings += event.doubts

    # A notice dated after the evaluation day has not happened yet.
    notices = [n for n in event.notices if n.date is None or n.date <= as_of]
    notice = min((n.date for n in notices if n.date), default=None)
    undated_notice = any(n.date is None for n in notices)

    def result(row: int, status: Status, reason: str, basis: list[str], **extra) -> Assessment:
        # With conflicting dates the earliest one gives the safe deadline.
        needs_deadline = status not in (Status.NOTICE_NOT_REQUIRED, Status.NOT_QUALIFYING)
        deadline = starts[0] + window if starts and needs_deadline else None
        return Assessment(
            event_id=event.id,
            status=status,
            rule_row=row,
            rule_version=version,
            as_of=as_of,
            start=start,
            end=end,
            deadline=deadline,
            days_left=(deadline - as_of).days if deadline else None,
            notice_date=notice,
            basis=[f"YİGŞ madde 29/{p}" for p in basis],
            reason=reason,
            warnings=warnings + ([HOLIDAY_WARNING] if deadline else []),
            **extra,
        )

    review = Status.NEEDS_REVIEW

    if event.cause is Cause.ADMINISTRATION:
        return result(
            1,
            Status.NOTICE_NOT_REQUIRED,
            "Gecikme idareden kaynaklanıyor. Bu durumda 20 gün içinde yazılı bildirim şartı aranmaz.",
            ["4", "7"],
        )
    if event.cause in NON_QUALIFYING:
        return result(
            2, Status.NOT_QUALIFYING, "Olay, şartnamede sayılan mücbir sebep türlerine girmiyor.", ["2"]
        )

    # Row 3: anything that would force us to guess.
    if event.cause not in FORCE_MAJEURE:
        return result(
            3, review, "Olayın mücbir sebep türüne girip girmediği belgelerden anlaşılmıyor.", ["2"]
        )
    if not starts:
        return result(3, review, "Olayın başlangıç tarihi belgelerde açıkça yazmıyor.", ["7"])
    if start is None or len(ends) > 1 or event.doubts or (event.ongoing and end and end < as_of):
        return result(3, review, "Belgelerdeki tarihler çelişiyor veya doğrulanamadı.", ["7"])
    if end and end < start:
        return result(3, review, "Bitiş tarihi başlangıçtan önce görünüyor.", ["7"])
    if notice and notice < start:
        return result(3, review, "Bildirim tarihi olaydan önce görünüyor.", ["7"])
    if start > as_of:
        return result(3, review, "Olay, değerlendirme gününden sonra başlıyor.", ["7"])

    if notice and notice <= start + window:
        return result(
            4,
            Status.NOTICE_GIVEN,
            f"{fmt(notice)} tarihli yazılı bildirim 20 günlük süre içinde. Bu, hakkın kazanıldığı anlamına gelmez.",
            ["3", "7"],
        )
    if undated_notice:
        return result(6, review, "Bildirim bulundu ama tarihi doğrulanamadı.", ["7", "8"])
    if notice and end and notice > end + window:
        return result(
            5,
            Status.NOTICE_EXPIRED,
            f"Bildirim {fmt(notice)} tarihinde, olay bittikten sonraki 20 gün de geçtikten sonra yapılmış.",
            ["7", "8"],
        )
    if notice:
        return result(
            6,
            review,
            "Bildirim ilk 20 günden sonra yapılmış. Geçerliliğini bir uzman değerlendirmeli.",
            ["7", "8"],
        )

    if as_of <= start + window:
        return result(7, Status.NOTICE_OPEN, "Yazılı bildirim bulunamadı ve süre henüz dolmadı.", ["7"])
    if end is None and not event.ongoing:
        return result(
            9, review, "İlk 20 gün geçmiş ve olayın bitip bitmediği belgelerden anlaşılmıyor.", ["7", "8"]
        )
    if end is None or end >= as_of:
        return result(
            8,
            Status.CONTINUING,
            "Olay sürüyor. Bugün yapılacak bildirim en fazla 20 gün geriye dönük dikkate alınabilir.",
            ["8"],
            covered_from=as_of - window,
        )
    if as_of <= end + window:
        return result(
            9,
            review,
            "İlk 20 gün geçmiş, olayın bitişinden itibaren 20 gün geçmemiş. "
            "Sürenin hangisinden sayılacağını bir uzman değerlendirmeli.",
            ["7", "8"],
        )
    return result(
        10, Status.NOTICE_EXPIRED, "Yazılı bildirim bulunamadı ve bildirim süresi doldu.", ["7", "8"]
    )


def conditions(event: Event, assessment: Assessment) -> list[Condition]:
    """Checklist for the reviewer: what the folder contains and what only a human can judge."""
    if assessment.status is Status.NOT_QUALIFYING:
        return []
    human = ConditionState.HUMAN
    judged = [
        Condition(label="Yüklenicinin kusuru yok", state=human, detail="İnsan değerlendirmesi gerekir."),
        Condition(label="Olay işi engelliyor", state=human, detail="İnsan değerlendirmesi gerekir."),
        Condition(label="Yüklenici engeli gideremiyor", state=human, detail="İnsan değerlendirmesi gerekir."),
    ]
    if event.cause is Cause.ADMINISTRATION:
        return judged

    label = "Süresinde yazılı bildirim"
    sources = ", ".join(dict.fromkeys(n.evidence.doc_id for n in event.notices if n.evidence))
    if assessment.status is Status.NOTICE_GIVEN:
        detail = f"{sources or 'Klasörde bulundu'}. Muhatabının idare olduğunu kontrol edin."
        notice = Condition(label=label, state=ConditionState.FOUND, detail=detail)
    elif event.notices:
        detail = f"{sources or 'Bildirim var'}. Süresi ve muhatabı kontrol edilmeli."
        notice = Condition(label=label, state=human, detail=detail)
    else:
        detail = "İdareye yazılmış bildirim bulunamadı."
        notice = Condition(label=label, state=ConditionState.MISSING, detail=detail)
    if event.official_documents:
        names = ", ".join(dict.fromkeys(e.doc_id for e in event.official_documents))
        official = Condition(label="Yetkili merci belgesi", state=ConditionState.FOUND, detail=names)
    else:
        official = Condition(
            label="Yetkili merci belgesi",
            state=ConditionState.MISSING,
            detail="Klasörde bulunamadı, temin edilmeli.",
        )
    return [notice, official, *judged]
