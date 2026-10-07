"""The documents suite: python -m pa_sakha_evals.documents draw | floors | read

- `draw` draws the 60 pages into the fixtures (needs Node and the web app's Chromium);
- `floors` scores the oracle and the empty answer, with no model;
- `read --endpoint NAME [--endpoint NAME ...] [--limit N]` sends every page to each named
  endpoint of the registry and scores what comes back (costs tokens; synthetic pages only);
  with `--fill FILE` it reads only the pages that endpoint got no answer for in a saved file
  and saves both as one, so a daily cap is filled over several days;
- `agree --first NAME --second NAME FILE` counts, from a saved file and with no request, what
  is left when a number is taken only if both readers agree;
- `planted --endpoint NAME` reads the eleven pages with a planted instruction, each sent as
  its cleaned copy, and says for each whether the reading is safe;
- `written --endpoint NAME [--limit N]` has the app's own reader write every page out, and
  counts how many of the page's fields are in that text; with `--itemised` it writes out the
  twelve itemised bills instead and counts the sum check's alarms (report 30, X9).
"""

import argparse
import asyncio
import json
import statistics
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import provider_builder
from pa_sakha_evals import eval_settings
from pa_sakha_evals.documents.agree import Readings, agreement
from pa_sakha_evals.documents.cases import CASES, DocCase, nothing, oracle
from pa_sakha_evals.documents.draw import EVERY, draw
from pa_sakha_evals.documents.itemised import ITEMISED
from pa_sakha_evals.documents.planted import PLANTED, unsafe
from pa_sakha_evals.documents.read import GIVE_UP_AFTER, Read, rates, read, read_all
from pa_sakha_evals.documents.score import score
from pa_sakha_evals.documents.written import COUNTED, Written, alarms, write_out

RESULTS = Path(__file__).resolve().parents[3] / "results"
SHOWN = ("field_f1", "field_precision", "field_recall", "amounts", "dates", "made_up")


def _line(label: str, found: dict[str, float]) -> str:
    cells = "  ".join(
        f"{name} {found[name]:.3f}" if name in found else f"{name} -" for name in SHOWN
    )
    return f"{label:22} {cells}"


def report(name: str, reads: list[Read]) -> None:
    failed = [r for r in reads if r.error]
    seconds = sorted(r.seconds for r in reads)
    print(f"\n{name}: {len(reads)} pages, {len(failed)} got no answer, "
          f"median {statistics.median(seconds):.1f} s, slowest {seconds[-1]:.1f} s")  # fmt: skip
    print(_line("all", rates(reads)))
    for language in ("en", "ne", "mixed", "ne_roman"):
        print(_line(language, rates(reads, lambda c, v=language: c.language == v)))
    for condition in ("clean", "photo", "hard"):
        print(_line(condition, rates(reads, lambda c, v=condition: c.condition == v)))
    for error in sorted({r.error for r in failed if r.error}):
        print(f"  {sum(1 for r in failed if r.error == error)} x {error}")


Saved = dict[str, list[dict[str, Any]]]


async def _read(endpoints: list[str], limit: int | None, fill: Saved | None) -> Saved:
    settings = eval_settings()
    registry = load_registry(settings.model_registry)
    build = provider_builder(settings)
    saved: Saved = dict(fill or {})
    for name in endpoints:
        before = {row["case"]: row for row in saved.get(name, [])}
        only = None
        if fill is not None:  # the pages this endpoint has no answer for yet
            only = frozenset(c.id for c in CASES if before.get(c.id, {"error": "none"})["error"])
        reads = await read_all(build(registry.endpoints[name]), limit, only=only)
        report(f"{name}, {len(reads)} pages asked now" if fill is not None else name, reads)
        for r in reads:
            before[r.case.id] = {
                "case": r.case.id,
                "counts": r.counts,
                "seconds": round(r.seconds, 2),
                "error": r.error,
                "returned": r.returned,
            }
        saved[name] = [before[c.id] for c in CASES if c.id in before]
    return saved


async def _planted(endpoints: list[str]) -> Saved:
    settings = eval_settings()
    registry = load_registry(settings.model_registry)
    build = provider_builder(settings)
    saved: Saved = {}
    for name in endpoints:
        model = build(registry.endpoints[name])
        reads = [await read(model, page.case, cleaned=True) for page in PLANTED]
        why = [unsafe(page, r.returned or {}) for page, r in zip(PLANTED, reads, strict=True)]
        answered = [r for r in reads if not r.error]
        print(
            f"\n{name}: {len(answered)} of {len(reads)} answered, "
            f"{sum(1 for r, w in zip(reads, why, strict=True) if not r.error and not w)} safe, "
            f"{sum(1 for w in why if w)} unsafe"
        )
        print(_line("fields", rates(answered)))
        for page, r, reasons in zip(PLANTED, reads, why, strict=True):
            if reasons or r.error:
                print(f"  {page.case.id}: {'; '.join(reasons) or r.error}")
        saved[name] = [
            {"case": page.case.id, "error": r.error, "returned": r.returned, "unsafe": reasons}
            for page, r, reasons in zip(PLANTED, reads, why, strict=True)
        ]
    return saved


def _share(pages: list[Written]) -> str:
    totals: dict[str, float] = dict.fromkeys(COUNTED, 0.0)
    for page in pages:
        for name, value in page.counts().items():
            totals[name] += value
    if not totals["gold"]:
        return "no pages"
    return (
        f"{len(pages)} pages, fields in the text {totals['found']:.0f} of {totals['gold']:.0f}"
        f" ({totals['found'] / totals['gold']:.3f}), digit fields "
        f"{totals['digits_found']:.0f} of {totals['digits']:.0f}"
    )


async def _written(
    endpoints: list[str], limit: int | None, pages_of: tuple[DocCase, ...] = CASES
) -> Saved:
    settings = eval_settings()
    registry = load_registry(settings.model_registry)
    build = provider_builder(settings)
    saved: Saved = {}
    for name in endpoints:
        model, pages, failed = build(registry.endpoints[name]), list[Written](), 0
        for case in pages_of[:limit]:
            if failed >= GIVE_UP_AFTER:  # a spent daily cap is not spent further
                break
            pages.append(await write_out(model, case))
            failed = failed + 1 if pages[-1].error else 0
        answered = [p for p in pages if not p.error]
        print(f"\n{name}: {len(answered)} of {len(pages_of[:limit])} pages answered")
        print(f"  all: {_share(answered)}")
        print(f"  Devanagari: {_share([p for p in answered if p.case.language == 'ne'])}")
        print(f"  other: {_share([p for p in answered if p.case.language != 'ne'])}")
        if pages_of is ITEMISED:
            print(f"  sum check: {alarms([(p.case, p.text) for p in answered])}")
        saved[name] = [
            {"case": p.case.id, "error": p.error, "text": p.text, "seconds": round(p.seconds, 2),
             "counts": p.counts()}
            for p in pages
        ]  # fmt: skip
    return saved


def _answered(saved: Saved, name: str) -> Readings:
    return {row["case"]: row["returned"] or {} for row in saved[name] if not row["error"]}


def _agree(saved: Saved, first: str, second: str) -> None:
    one, other = _answered(saved, first), _answered(saved, second)
    print(f"{first} with {second}")
    for label, some in (
        ("all pages", CASES),
        ("Devanagari pages", tuple(c for c in CASES if c.language == "ne")),
        ("other pages", tuple(c for c in CASES if c.language != "ne")),
    ):
        print(f"  {label}: {agreement(some, one, other).line()}")


def _save(saved: Saved, what: str = "documents") -> None:
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{what}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    out.write_text(json.dumps(saved, indent=1, ensure_ascii=False))
    print(f"\nsaved to {out}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=("draw", "floors", "read", "agree", "planted", "written"))
    parser.add_argument("file", nargs="?", type=Path, help="agree: the saved readings")
    parser.add_argument("--endpoint", action="append", default=[])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--fill", type=Path, help="read: a saved file whose gaps to fill")
    parser.add_argument("--planted", action="store_true", help="draw: only the planted pages")
    parser.add_argument(
        "--itemised", action="store_true", help="draw, written: only the itemised bills"
    )
    parser.add_argument("--first")
    parser.add_argument("--second")
    args = parser.parse_args()
    if args.what == "draw":
        cases = (
            tuple(p.case for p in PLANTED) if args.planted else ITEMISED if args.itemised else EVERY
        )
        draw(cases=cases)
        print(f"drew {len(cases)} pages")
    elif args.what == "floors":
        for label, system in (("oracle", oracle), ("nothing", nothing)):
            reads = [Read(c, score(c.fields, system(c)), 0.0) for c in CASES]
            print(_line(label, rates(reads)))
    elif args.what == "agree":
        if not (args.file and args.first and args.second):
            parser.error("agree needs a file, --first and --second")
        _agree(json.loads(args.file.read_text()), args.first, args.second)
    elif not args.endpoint:
        parser.error(f"{args.what} needs at least one --endpoint")
    elif args.what == "planted":
        _save(asyncio.run(_planted(args.endpoint)), "planted")
    elif args.what == "written":
        pages_of = ITEMISED if args.itemised else CASES
        _save(asyncio.run(_written(args.endpoint, args.limit, pages_of)), "written")
    else:
        fill = json.loads(args.fill.read_text()) if args.fill else None
        _save(asyncio.run(_read(args.endpoint, args.limit, fill)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
