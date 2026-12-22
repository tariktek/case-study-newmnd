"""Runs both systems on the synthetic folder and writes reports/eval.md.

uv run python -m evals.run                 # calls the model
uv run python -m evals.run --from-saved    # rebuilds the report from the last saved runs
uv run python -m evals.run --name eval-x   # writes reports/eval-x.md, for another model
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

from evals.baseline import run_baseline
from evals.score import Predicted, Score, score
from sure_bekcisi.extract import Extraction
from sure_bekcisi.ingest import Document, read_folder
from sure_bekcisi.llm import CallRecord, LLMError, from_env
from sure_bekcisi.pipeline import RunRecord, assess_run, run_documents

ROOT = Path(__file__).parents[1]
REPORTS = ROOT / "reports"

# Only the flood depends on the day. Same values as hand-written rule cases 2 and 3.
BOUNDARY_DAYS = {
    "2026-03-23": {"status": "NOTICE_OPEN", "days_left": 0},
    "2026-03-24": {"status": "NOTICE_EXPIRED", "days_left": -1},
}
AGENT, BASELINE = "Ajan", "Tek prompt"


class EvalRun(BaseModel):
    system: str
    run: int
    as_of: date
    predicted: list[Predicted] = []
    calls: list[CallRecord] = []
    # Quotes the agent refused to show. Always 0 for the baseline, which has no check.
    quotes_rejected: int = 0
    failure: str | None = None
    # Raw claims of the agent, kept for error analysis.
    extraction: Extraction | None = None


class SavedRuns(BaseModel):
    created_at: datetime
    runs: list[EvalRun]


def labels_for(expected: dict, as_of: str) -> dict:
    labels = copy.deepcopy(expected)
    if as_of in BOUNDARY_DAYS:
        next(e for e in labels["events"] if e["key"] == "sel").update(BOUNDARY_DAYS[as_of])
    return labels


def agent_runs(number: int, documents: list[Document], days: list[date], now: datetime) -> list[EvalRun]:
    """One extraction serves every day, because the agent's model never sees the day."""
    record: RunRecord = run_documents(documents, from_env(), created_at=now, narratives=False)
    runs = []
    for day in days:
        predicted = [
            Predicted(
                title=e.title,
                cause=e.cause,
                start_dates=e.start_candidates,
                end_dates=e.end_candidates,
                status=a.status,
                deadline=a.deadline,
                days_left=a.days_left,
                evidence=[q.model_dump() for q in e.evidence],
            )
            for e, a in assess_run(record, day)
        ]
        runs.append(
            EvalRun(
                system=AGENT,
                run=number,
                as_of=day,
                predicted=predicted,
                calls=record.calls,
                quotes_rejected=record.verified.quotes_rejected,
                failure=record.needs_review_reason,
                extraction=record.extraction if day == days[0] else None,
            )
        )
    return runs


def baseline_run(number: int, documents: list[Document], day: date) -> list[EvalRun]:
    llm = from_env()
    run = EvalRun(system=BASELINE, run=number, as_of=day)
    try:
        run.predicted = [Predicted(**e.model_dump()) for e in run_baseline(documents, day, llm).events]
    except LLMError as exc:
        run.failure = str(exc)
    run.calls = llm.calls
    return [run]


def spread(values: list[float], digits: int = 0) -> str:
    low, high = min(values), max(values)
    text = f"{low:.{digits}f}" if low == high else f"{low:.{digits}f} - {high:.{digits}f}"
    return text.replace(".", ",")


def ratio(pairs: list[tuple[int, int]]) -> str:
    good, total = sum(g for g, _ in pairs), sum(t for _, t in pairs)
    return f"{good}/{total}" + (f" (%{100 * good / total:.0f})" if total else "")


def render_report(saved: SavedRuns, expected: dict, documents: list[Document], analysis: str = "") -> str:
    main_day = expected["as_of"]
    scored: list[tuple[EvalRun, Score]] = [
        (r, score(r.predicted, labels_for(expected, r.as_of.isoformat()), documents)) for r in saved.runs
    ]
    main = {
        s: [(r, x) for r, x in scored if r.system == s and r.as_of.isoformat() == main_day]
        for s in (AGENT, BASELINE)
    }
    count = {s: len(v) for s, v in main.items()}
    call = saved.runs[0].calls[0]
    versions = sorted({c.prompt_version for r in saved.runs for c in r.calls})

    def row(label: str, target: str, cell) -> str:
        return f"| {label} | {target} | {cell(main[AGENT])} | {cell(main[BASELINE])} |"

    def cost(rows) -> str:
        values = [sum(c.cost_usd or 0 for c in r.calls) for r, _ in rows]
        return (
            spread(values, 3)
            if all(c.cost_usd is not None for r, _ in rows for c in r.calls)
            else "bilinmiyor"
        )

    lines = [
        "# Ölçüm raporu",
        "",
        "Sentetik veri: 12 belge, 4 etiketli olay, 1 zararsız ek olay. Bu örnek istatistiksel kanıt değildir.",
        "",
        f"- Tarih: {saved.created_at:%d.%m.%Y %H:%M}",
        f"- Model: `{call.model}`, effort `{call.effort}`, sağlayıcı `{call.provider}`",
        f"- Prompt sürümleri: {', '.join(f'`{v}`' for v in versions)}",
        f"- Tekrar: {AGENT} {count[AGENT]}, {BASELINE} {count[BASELINE]}",
        "- Komut: `uv run python -m evals.run`",
        "",
        f"## Sonuç, değerlendirme günü {date.fromisoformat(main_day):%d.%m.%Y}",
        "",
        "Sayılar tüm tekrarların toplamıdır. Aralıklar en düşük ve en yüksek tekrarı gösterir. "
        "Hedefler ölçümden önce `plan.md` içinde yazıldı.",
        "",
        f"| Metrik | Hedef | {AGENT} | {BASELINE} |",
        "|---|---|---|---|",
        row("Bulunan olay", "hepsi", lambda v: ratio([(s.found, s.expected) for _, s in v])),
        row("Kaçırılan olay, tekrar başına", "0", lambda v: spread([s.expected - s.found for _, s in v])),
        row("Yanlış alarm, tekrar başına", "en fazla 1", lambda v: spread([s.false_alarms for _, s in v])),
        row(
            "Olay tarihi doğruluğu",
            "%90 ve üzeri",
            lambda v: ratio([(s.dates_correct, s.expected) for _, s in v]),
        ),
        row("Bitiş tarihi doğruluğu", "-", lambda v: ratio([(s.ends_correct, s.ends) for _, s in v])),
        row("Durum doğruluğu", "-", lambda v: ratio([(s.status_correct, s.expected) for _, s in v])),
        row(
            "Son gün ve kalan gün doğruluğu",
            "-",
            lambda v: ratio([(s.deadlines_correct, s.expected) for _, s in v]),
        ),
        row(
            "Gösterilen alıntı belgede var",
            "%100",
            lambda v: ratio([(s.quotes_valid, s.quotes) for _, s in v]),
        ),
        row(
            "Belirsiz olayı insana devretme",
            "%100",
            lambda v: ratio([(s.uncertain_handed_over, s.uncertain) for _, s in v]),
        ),
        row("Süre, saniye", "ölç", lambda v: spread([sum(c.seconds for c in r.calls) for r, _ in v], 1)),
        row("Maliyet, USD (liste fiyatı)", "ölç", cost),
        row("Girdi token", "ölç", lambda v: spread([sum(c.input_tokens for c in r.calls) for r, _ in v])),
        row("Çıktı token", "ölç", lambda v: spread([sum(c.output_tokens for c in r.calls) for r, _ in v])),
        "",
        f"{AGENT} süresi ve maliyeti yalnızca olay çıkarma adımıdır, taslak yazımı dahil değildir. "
        f"Ajanın gösterilmeden reddettiği alıntı sayısı: {sum(r.quotes_rejected for r, _ in main[AGENT])}. "
        "Reddedilenler gösterilmediği için ajanın alıntı oranı tasarım gereği %100'dür.",
        "",
        "## Tuzaklar",
        "",
        f"| Tuzak | {AGENT} | {BASELINE} |",
        "|---|---|---|",
    ]
    for trap in main[AGENT][0][1].traps_passed:
        cells = [ratio([(int(s.traps_passed[trap]), 1) for _, s in main[x]]) for x in (AGENT, BASELINE)]
        lines.append(f"| {trap} | {cells[0]} | {cells[1]} |")

    lines += [
        "",
        "## Sınır günleri: selin durumu ve kalan günü",
        "",
        "Son gün 23.03.2026. Ajan her gün için aynı çıkarımı kullanır, yeni model çağrısı yapmaz. "
        "Tek prompt her gün için yeniden çalışır.",
        "",
        f"| Değerlendirme günü | Beklenen | {AGENT} | {BASELINE} |",
        "|---|---|---|---|",
    ]
    for day, want in BOUNDARY_DAYS.items():
        cells = []
        for system in (AGENT, BASELINE):
            runs = [s for r, s in scored if r.system == system and r.as_of.isoformat() == day]
            good = sum(
                not any(
                    e.startswith(("DURUM (sel)", "SON GÜN (sel)", "KAÇIRILDI: Karaçay")) for e in s.errors
                )
                for s in runs
            )
            cells.append(f"{good}/{len(runs)}")
        lines.append(
            f"| {date.fromisoformat(day):%d.%m.%Y} | {want['status']}, {want['days_left']} gün | {cells[0]} | {cells[1]} |"
        )

    lines += [
        "",
        "## Hatalar",
        "",
        "Ajan sınır günlerinde aynı çıkarımı kullandığı için o günlerde yalnızca selle ilgili hataları listelenir. Tek prompt'un bütün hataları listelenir.",
        "",
    ]
    found = False
    for r, s in scored:
        errors = s.errors
        if r.as_of.isoformat() != main_day and r.system == AGENT:
            errors = [e for e in errors if "(sel)" in e or "Karaçay" in e]
        for error in ([f"ÇALIŞTIRMA: {r.failure}"] if r.failure else []) + errors:
            found = True
            lines.append(f"- {r.system}, tekrar {r.run}, {r.as_of:%d.%m.%Y}: {error}")
    if not found:
        lines.append("Hiçbir tekrarda etiketten sapma yok.")
    if analysis:
        lines += ["", analysis.strip()]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--from-saved", action="store_true")
    parser.add_argument("--name", default="eval")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv(ROOT / ".env")
    saved_path, report_path = REPORTS / f"{args.name}_runs.json", REPORTS / f"{args.name}.md"

    expected = json.loads((ROOT / "data" / "project_expected.json").read_text(encoding="utf-8"))
    documents, warnings = read_folder(ROOT / "data" / "project")
    if warnings:
        sys.exit("Belgeler okunamadı: " + "; ".join(warnings))

    if not args.from_saved:
        now = datetime.now()
        days = [date.fromisoformat(d) for d in (expected["as_of"], *BOUNDARY_DAYS)]
        with ThreadPoolExecutor(args.parallel) as pool:
            jobs = [pool.submit(agent_runs, n, documents, days, now) for n in range(1, args.runs + 1)]
            jobs += [
                pool.submit(baseline_run, n, documents, d) for n in range(1, args.runs + 1) for d in days
            ]
            runs = [run for job in jobs for run in job.result()]
        saved_path.write_text(
            SavedRuns(created_at=now, runs=runs).model_dump_json(indent=1), encoding="utf-8", newline="\n"
        )

    saved = SavedRuns.model_validate_json(saved_path.read_text(encoding="utf-8"))
    analysis_path = ROOT / "evals" / f"{args.name}_analysis.md"
    analysis = analysis_path.read_text(encoding="utf-8") if analysis_path.exists() else ""
    report_path.write_text(
        render_report(saved, expected, documents, analysis), encoding="utf-8", newline="\n"
    )
    print(report_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
