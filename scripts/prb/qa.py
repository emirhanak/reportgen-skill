"""Inspect the finished PDF the way a print checker would: size, margins, fonts, contrast, gaps."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pymupdf

from .theme import contrast

MM = 72 / 25.4
A4 = (595.28, 841.89)
MARGIN_X, TOP, BOTTOM = 18 * MM, 23 * MM, 841.89 - 19 * MM
MIN_TEXT = 7.4


def content_text(page, is_cover: bool) -> str:
    """Page text without the running header and footer."""
    clip = None if is_cover else pymupdf.Rect(0, TOP - 2, A4[0], BOTTOM + 2)
    return page.get_text(clip=clip).replace("\u00a0", " ")


def _spans(page) -> list[dict]:
    spans = []
    for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if span["text"].strip():
                    x0, _, x1, _ = span["bbox"]
                    base = span["origin"][1]
                    spans.append({**span, "box": pymupdf.Rect(x0, base - span["size"] * 0.68, x1, base + span["size"] * 0.12)})
    return spans


def inspect(pdf: Path, theme: dict, has_cover: bool) -> dict:
    problems, warnings, texts, fills = [], [], [], []
    families = {font["family"].replace(" ", "").lower() for font in theme["fonts"].values()}
    with pymupdf.open(pdf) as document:
        for number, page in enumerate(document, start=1):
            cover = has_cover and number == 1
            spans = _spans(page)
            texts.append(content_text(page, cover))
            where = f"page {number}"
            if abs(page.rect.width - A4[0]) > 1 or abs(page.rect.height - A4[1]) > 1:
                problems.append(f"{where}: size is {page.rect.width / MM:.0f} x {page.rect.height / MM:.0f} mm, not A4")
            if not spans:
                problems.append(f"{where}: blank page")
                continue
            problems += _check_spans(where, spans, families, cover, bool(theme["logo"]))
            problems += _check_contrast(where, page, spans)
            if not cover:
                problems += _check_heading(where, spans, theme)
                fills.append((number, _fill(page, spans)))
        problems += _check_fonts(document)
        count = len(document)
    for number, fill in fills:
        if number == count and fill < 0.14 and count > 2:
            warnings.append(f"page {number}: only {fill:.0%} full. Tighten earlier pages so the tail disappears")
        elif number != count and fill < 0.55:
            warnings.append(f"page {number}: only {fill:.0%} full. Move a block up, or drop a forced page break")
    return {"pages": count, "problems": problems, "warnings": warnings, "texts": texts, "fill": dict(fills)}


def _check_spans(where, spans, families, cover, has_logo) -> list[str]:
    problems = []
    for span in spans:
        name, text, box = span["font"].split("+")[-1].lower(), span["text"].strip()[:60], span["box"]
        in_logo = cover and has_logo and box.y1 < 34 * MM  # a logo may bring its own lettering
        if not in_logo and not any(name.startswith(family) for family in families):
            problems.append(f"{where}: {text!r} fell back to font {span['font']}; the report font lacks a character")
        if "\ufffd" in span["text"]:
            problems.append(f"{where}: unreadable character in {text!r}")
        if span["size"] < MIN_TEXT:
            problems.append(f"{where}: {text!r} is {span['size']:.1f} pt, smaller than {MIN_TEXT}")
        left, right = (0, A4[0]) if cover else (MARGIN_X, A4[0] - MARGIN_X)
        if box.x0 < left - 1.5 or box.x1 > right + 1.5 or box.y1 > A4[1]:
            problems.append(f"{where}: {text!r} crosses the page margin")
    problems += _overlaps(where, spans)
    return problems


def _overlaps(where, spans) -> list[str]:
    problems, ordered = [], sorted(spans, key=lambda s: s["box"].y0)
    for index, first in enumerate(ordered):
        for second in ordered[index + 1:]:
            if second["box"].y0 >= first["box"].y1:
                break
            shared = first["box"] & second["box"]
            if not shared.is_empty and shared.width > 1.2 and shared.height > 1.2:
                problems.append(f"{where}: {first['text'].strip()[:40]!r} overlaps {second['text'].strip()[:40]!r}")
    return problems


def _check_contrast(where, page, spans) -> list[str]:
    scale = 2
    image, problems = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False), []
    for span in spans:
        box = span["box"]
        x0, x1 = max(0, int(box.x0 * scale) - 2), min(image.width - 1, int(box.x1 * scale) + 2)
        y0, y1 = max(0, int(box.y0 * scale) - 2), min(image.height - 1, int(box.y1 * scale) + 2)
        step = max(1, (x1 - x0) // 24)
        ring = [image.pixel(x, y) for x in range(x0, x1 + 1, step) for y in (y0, y1)]
        background = "#%02X%02X%02X" % Counter(ring).most_common(1)[0][0]
        ratio = contrast(f"#{span['color']:06X}", background)
        if ratio < (3 if span["size"] >= 18 else 4.5) - 0.05:
            problems.append(f"{where}: {span['text'].strip()[:40]!r} contrast is {ratio:.1f}:1 on {background}")
    return problems


def _check_heading(where, spans, theme) -> list[str]:
    """A heading with nothing under it belongs on the next page."""
    family = theme["fonts"]["heading"]["family"].replace(" ", "").lower()
    body = [s for s in spans if TOP - 2 < s["box"].y0 < BOTTOM + 2]
    if not body:
        return []
    last = max(body, key=lambda s: s["box"].y1)
    if last["size"] >= 11.5 and last["font"].split("+")[-1].lower().startswith(family) and last["box"].y0 > A4[1] * 0.5:
        return [f"{where}: heading {last['text'].strip()[:50]!r} is stranded at the bottom"]
    heads = [s for s in body if 11.5 <= s["size"] < 12.4 and s["font"].split("+")[-1].lower().startswith(family)]
    if heads:
        title = max(heads, key=lambda s: s["box"].y1)
        below = [s for s in body if s["box"].y0 >= title["box"].y1 - 3]
        caption = re.match(r"\w+ \d+(\.|$)", " ".join(s["text"].strip() for s in below))
        only_caption = all(s["box"].y0 - title["box"].y1 < 20 for s in below)  # column names start lower
        if title["box"].y0 > A4[1] * 0.5 and caption and only_caption:
            return [f"{where}: title {title['text'].strip()[:50]!r} is stranded at the bottom, its table or chart starts on the next page"]
    return []


def _fill(page, spans) -> float:
    ends = [s["box"].y1 for s in spans if TOP - 2 < s["box"].y0 < BOTTOM + 2]
    ends += [d["rect"].y1 for d in page.get_drawings() if TOP <= d["rect"].y1 <= BOTTOM + 2]
    return (max(ends, default=TOP) - TOP) / (BOTTOM - TOP)


def _check_fonts(document) -> list[str]:
    names = {(font[3], font[1]) for page in document for font in page.get_fonts(full=True)}
    return [f"font {name} is not embedded" for name, extension in sorted(names) if extension == "n/a" and "Type3" not in name]


def section_pages(pdf: Path) -> list[tuple[str, int]]:
    with pymupdf.open(pdf) as document:
        return [(title, page) for _, title, page in document.get_toc()]


def link_pages(pdf: Path) -> list[int]:
    """Target page of each internal link in reading order; the contents list is the only link user."""
    targets = []
    with pymupdf.open(pdf) as document:
        for page in document:
            links = [link for link in page.get_links() if link["kind"] in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED)]
            for link in sorted(links, key=lambda item: item["from"].y0):
                target = link.get("page", -1)
                if isinstance(target, str) or target < 0:
                    target = document.resolve_names().get(link.get("nameddest") or link.get("name"), {}).get("page", -1)
                targets.append(int(target) + 1)
    return targets


def previews(pdf: Path, folder: Path, dpi: int = 90) -> list[Path]:
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("page-*.png"):
        old.unlink()
    files = []
    with pymupdf.open(pdf) as document:
        for number, page in enumerate(document, start=1):
            files.append(folder / f"page-{number:02d}.png")
            page.get_pixmap(dpi=dpi).save(files[-1])
    images = [Image.open(file).convert("RGB") for file in files]
    columns = min(4, len(images))
    width, height = 420, round(420 * 1.4142)
    sheet = Image.new("RGB", (columns * (width + 14) + 14, -(-len(images) // columns) * (height + 14) + 14), "#C9CED1")
    for index, image in enumerate(images):
        sheet.paste(image.resize((width, height), Image.LANCZOS), (14 + index % columns * (width + 14), 14 + index // columns * (height + 14)))
    sheet.save(folder / "contact-sheet.png")
    return files


def finish(pdf: Path, target: Path, meta: dict) -> None:
    with pymupdf.open(pdf) as document:
        document.set_metadata({"title": meta["title"], "author": meta.get("author") or meta["org"], "subject": meta.get("subtitle", ""),
                               "creator": "ReportGen", "producer": "", "keywords": ""})
        document.save(target, garbage=3, deflate=True)
