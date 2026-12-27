#!/usr/bin/env python3
"""ReportGen: data + report spec -> checked A4 PDF.

  python report.py doctor                       check browser, packages and fonts
  python report.py profile data.csv [--sheet S] look at the data before writing a word
  python report.py build report.json [--out DIR]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from prb import browser, data, fmt  # noqa: E402
from prb.context import Context, SpecError  # noqa: E402
from prb.theme import ROOT, ThemeError, load_theme  # noqa: E402

PACKAGES = {"pymupdf": "pymupdf", "pandas": "pandas", "openpyxl": "openpyxl", "PIL": "pillow"}


def doctor() -> int:
    missing = [package for module, package in PACKAGES.items() if importlib.util.find_spec(module) is None]
    print("packages:", "ok" if not missing else f"MISSING. Run: {sys.executable} -m pip install {' '.join(missing)}")
    try:
        print("browser: ", browser.find_browser())
        no_browser = False
    except browser.BrowserError as exc:
        print("browser:  MISSING.", exc)
        no_browser = True
    print("themes:  ", ", ".join(sorted(p.stem for p in (ROOT / "themes").glob("*.json"))))
    return 1 if missing or no_browser else 0


def slug(title: str) -> str:
    plain = title.translate(str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu"))
    return re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-") or "report"


def build(spec_path: Path, out_dir: Path | None) -> int:
    from prb import qa, render, verify
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    base, out_dir = spec_path.resolve().parent, (out_dir or spec_path.resolve().parent)
    name = spec.get("meta", {}).get("file") or slug(spec.get("meta", {}).get("title", "report"))
    work = out_dir / f"{name}-check"
    work.mkdir(parents=True, exist_ok=True)

    resolved = data.resolve(spec, base)
    theme = load_theme(spec.get("theme"), base)
    recalculated = verify.recalculate(spec, base, resolved)
    page, raw = work / "report.html", work / "raw.pdf"
    context, layout = _compose(spec, resolved, theme, render, qa, page, raw)

    look = qa.inspect(raw, theme, has_cover=spec.get("cover") is not False)
    printed = verify.audit_pdf(look["texts"], context.printed, context.used_metrics)
    problems = [("data", p) for p in recalculated["problems"]] + [("number", p) for p in printed["problems"]]
    problems += [("layout", f"{p['kind']}: {p['text']!r} {p['detail']}") for p in layout] + [("page", p) for p in look["problems"]]
    warnings = context.warnings + look["warnings"]

    final, draft = out_dir / f"{name}.pdf", out_dir / f"{name}-DRAFT.pdf"
    target, stale = (draft, final) if problems else (final, draft)
    qa.finish(raw, target, spec["meta"])
    raw.unlink()
    stale_note = f"\nNote: {stale.name} from an earlier build is still there and does not match this one." if stale.exists() else ""
    if stale.exists() and stale == draft:
        stale.unlink()
        stale_note = ""
    qa.previews(target, work)
    summary = {"pdf": str(target), "pages": look["pages"], "values_recalculated": recalculated["compared"],
               "numbers_traced": printed["numbers"], "problems": [f"{k}: {p}" for k, p in problems], "warnings": warnings,
               "fill": look["fill"], "metrics": {k: str(v) for k, v in resolved["metrics"].items()}}
    (work / "check.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{'NOT READY' if problems else 'READY'}: {target}")
    print(f"{look['pages']} pages, {recalculated['compared']} values recalculated, {printed['numbers']} printed numbers traced")
    for kind, text in problems[:40]:
        print(f"  FAIL {kind}: {text}")
    if len(problems) > 40:
        print(f"  ... {len(problems) - 40} more in {work / 'check.json'}")
    for text in warnings:
        print("  warn:", text)
    print(f"Look at every page: {work / 'contact-sheet.png'}{stale_note}")
    return 2 if problems else 0


def _compose(spec, resolved, theme, render, qa, page: Path, raw: Path):
    """Render once; when there is a contents list, render again with the real page numbers."""
    pages: dict[str, int] = {}
    for _ in range(3):
        context = Context(spec, resolved, theme)
        context.pages = pages
        page.write_text(render.document(context), encoding="utf-8")
        layout = browser.print_and_probe(page, raw)
        if "class=\"block toc\"" not in page.read_text(encoding="utf-8"):
            return context, layout
        targets = qa.link_pages(raw)
        if len(targets) != len(context.toc):
            raise SpecError(f"contents list: {len(context.toc)} sections but {len(targets)} links in the PDF")
        found = dict(zip((key for key, _ in context.toc), targets))
        if found == pages:
            return context, layout
        pages = found
    raise SpecError("contents list: page numbers did not settle")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    look = commands.add_parser("profile")
    look.add_argument("file", type=Path)
    look.add_argument("--sheet")
    make = commands.add_parser("build")
    make.add_argument("spec", type=Path)
    make.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            return doctor()
        if args.command == "profile":
            print(json.dumps(data.profile(args.file, args.sheet), ensure_ascii=False, indent=1))
            return 0
        return build(args.spec, args.out)
    except json.JSONDecodeError as exc:
        print(f"ERROR: spec is not valid JSON, line {exc.lineno}: {exc.msg}", file=sys.stderr)
    except (data.DataError, fmt.FormatError, SpecError, ThemeError, browser.BrowserError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
