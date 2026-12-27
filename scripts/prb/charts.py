"""Print-first SVG charts. One viewBox unit is one point, so font sizes are the printed sizes.

Shared rules: one value axis, highlight by colour and context in grey, direct labels where they
fit (measured with the real font), a legend from two series up, nothing encoded by colour alone.
"""
from __future__ import annotations

import math
from html import escape

from .theme import contrast, ink_on, mix, text_width

FULL_WIDTH = 493.0  # 174 mm
HALF_WIDTH = 233.0
LABEL = 8.2
SMALL = 7.5


class ChartError(ValueError):
    pass


class Canvas:
    def __init__(self, ctx, width: float):
        self.ctx, self.theme, self.width, self.parts = ctx, ctx.theme, width, []

    def measure(self, text, size=LABEL, weight=400) -> float:
        return text_width(self.theme, text, size, weight)

    def text(self, x, y, text, size=LABEL, weight=400, anchor="start", fill=None):
        color = fill or self.theme["ink"]
        self.ctx.keep(text)
        self.parts.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" font-weight="{weight}" '
                          f'text-anchor="{anchor}" fill="{color}">{escape(str(text))}</text>')

    def line(self, x1, y1, x2, y2, color=None, width=0.6, dash=None):
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                          f'stroke="{color or self.theme["line"]}" stroke-width="{width}"{extra}/>')

    def rect(self, x, y, w, h, fill):
        self.parts.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{max(w, 0):.2f}" height="{max(h, 0):.2f}" fill="{fill}"/>')

    def bar(self, x, y, w, h, fill, end):
        """Rectangle rounded only at the data end ('right', 'left', 'top', 'bottom')."""
        r = min(2.2, w / 2, h / 2)
        if r <= 0.3:
            return self.rect(x, y, w, h, fill)
        corners = {"right": (0, r, r, 0), "left": (r, 0, 0, r), "top": (r, r, 0, 0), "bottom": (0, 0, r, r)}[end]
        a, b, c, d = corners
        self.parts.append(
            f'<path fill="{fill}" d="M{x + a:.2f} {y:.2f}H{x + w - b:.2f}Q{x + w:.2f} {y:.2f} {x + w:.2f} {y + b:.2f}'
            f'V{y + h - c:.2f}Q{x + w:.2f} {y + h:.2f} {x + w - c:.2f} {y + h:.2f}H{x + d:.2f}'
            f'Q{x:.2f} {y + h:.2f} {x:.2f} {y + h - d:.2f}V{y + a:.2f}Q{x:.2f} {y:.2f} {x + a:.2f} {y:.2f}Z"/>')

    def svg(self, height, label) -> str:
        return (f'<svg class="chart" viewBox="0 0 {self.width:.0f} {height:.0f}" width="{self.width:.0f}pt" '
                f'height="{height:.0f}pt" role="img" aria-label="{escape(label, quote=True)}">{"".join(self.parts)}</svg>')

    def wrap(self, text, limit, size=LABEL, weight=400, lines=2) -> list[str]:
        words, rows = str(text).split(), [""]
        for word in words:
            trial = f"{rows[-1]} {word}".strip()
            if self.measure(trial, size, weight) <= limit or not rows[-1]:
                rows[-1] = trial
            else:
                rows.append(word)
        if len(rows) > lines or any(self.measure(row, size, weight) > limit + 0.5 for row in rows):
            raise ChartError(f"Label {text!r} does not fit in {lines} lines of {limit:.0f} pt. Shorten it or use a wider chart")
        return rows


def ticks(low: float, high: float, count: int = 4) -> list[float]:
    if high == low:
        high = low + 1
    raw = (high - low) / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(power * m for m in (1, 2, 2.5, 5, 10) if power * m >= raw * 0.999)
    first, last = math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9)
    return [round(step * i, 10) for i in range(first, last + 1)]


def axis_format(format_name: str, values: list[float]) -> str:
    """One style per axis: whole or compact numbers, decimals only when the step needs them."""
    top = max(abs(v) for v in values)
    if format_name.startswith("money"):
        return "moneyc" if top >= 10_000 else "money0"
    if format_name.startswith("pct"):
        return "pct0" if all(abs(v * 100 - round(v * 100)) < 1e-6 for v in values) else "pct1"
    if format_name in ("int", "num0", "compact"):
        return "compact" if top >= 10_000 else ("int" if all(float(v).is_integer() for v in values) else "num1")
    return format_name


def _rows(ctx, spec, *fields) -> list[dict]:
    rows = ctx.rows(spec["data"])
    if not rows:
        raise ChartError(f"Dataset {spec['data']!r} is empty")
    for field in fields:
        if field not in rows[0]:
            raise ChartError(f"Dataset {spec['data']!r} has no column {field!r}. Columns: {', '.join(rows[0])}")
    return rows


def _highlighted(spec, row, label, rows, value) -> bool:
    rule = spec.get("highlight")
    if rule is None:
        return not row.get("_other")
    if rule in ("max", "min"):
        candidates = [r[value] for r in rows if r[value] is not None and not r.get("_other")]
        return row[value] == (max if rule == "max" else min)(candidates) and not row.get("_other")
    return label in ([rule] if isinstance(rule, str) else rule)


def _tone(ctx, spec):
    tone = spec.get("tone")
    return ctx.theme["status"][tone] if tone else ctx.theme["categorical"][0]


def _legend(canvas: Canvas, names, colors, y=8.0) -> float:
    x = 0.0
    for name, color in zip(names, colors):
        width = canvas.measure(name) + 24
        if x + width > canvas.width + 12:
            x, y = 0.0, y + 13
        canvas.rect(x, y - 6.6, 8, 8, color)
        canvas.text(x + 12, y, name, fill=canvas.theme["ink"])
        x += width
    return y + 10


# ---------------------------------------------------------------- horizontal bars
def bars(ctx, spec, width):
    """Ranking. Optional `share` prints each row's share, `target` draws a target tick per row."""
    label, value = spec["label"], spec["value"]
    rows = _rows(ctx, spec, label, value)
    c, form = Canvas(ctx, width), spec.get("format", "int")
    names = [ctx.label(row[label], spec.get("label_format")) for row in rows]
    texts = [ctx.number(row[value], form) for row in rows]
    share = spec.get("share")
    shares = [ctx.number(row[share], "pct0") for row in rows] if share else []
    label_width = min(max(c.measure(n) for n in names), width * 0.36) + 8
    values_width = max(c.measure(t, weight=600) for t in texts) + 6
    share_width = (max(c.measure(t) for t in shares) + 14) if share else 0
    numbers = [row[value] or 0 for row in rows]
    target = spec.get("target")
    ends = numbers + [row[target] or 0 for row in rows if target]
    low, high = min(0, *ends), max(0, *ends)
    left_pad = values_width if low < 0 else 0
    plot = width - label_width - values_width - share_width - left_pad
    scale = plot / ((high - low) or 1)
    zero = label_width + left_pad - low * scale
    pitch = spec.get("pitch", 19 if len(rows) > 8 else 22)
    thick = min(12.5, pitch * 0.6)
    y = 4.0
    for row, name, text, number, index in zip(rows, names, texts, numbers, range(len(rows))):
        lines = c.wrap(name, label_width - 6)
        middle = y + pitch / 2
        strong = _highlighted(spec, row, name, rows, value)
        for i, part in enumerate(lines):
            c.text(0, middle + 2.9 + (i - (len(lines) - 1) / 2) * 9, part, weight=600 if strong and spec.get("highlight") else 400)
        color = (ctx.theme["status"]["bad"] if number < 0 else _tone(ctx, spec)) if strong else ctx.theme["context"]
        length = abs(number) * scale
        c.bar(zero if number >= 0 else zero - length, middle - thick / 2, length, thick, color, "right" if number >= 0 else "left")
        tip = zero + length + 4 if number >= 0 else zero - length - 4
        if target and row[target] is not None:
            mark = zero + row[target] * scale
            c.line(mark, middle - thick / 2 - 3, mark, middle + thick / 2 + 3, ctx.theme["ink"], 1.6)
            if number >= 0:
                tip = max(tip, mark + 4) if abs(mark - tip) < c.measure(text, weight=600) + 4 and mark >= tip - 4 else tip
        c.text(tip, middle + 2.9, text, weight=600, anchor="start" if number >= 0 else "end")
        if share:
            c.text(width, middle + 2.9, shares[index], anchor="end", fill=ctx.theme["soft"])
        y += pitch
    c.line(zero, 3, zero, y + 1, ctx.theme["soft"], 0.7)
    if target:
        y += 13
        c.line(1, y - 7, 1, y + 1, ctx.theme["ink"], 1.6)
        c.text(6, y - 0.4, spec.get("target_label", ctx.t("target")), size=SMALL, fill=ctx.theme["soft"])
    return c.svg(y + 5, spec["title"])


# ---------------------------------------------------------------- columns
def columns(ctx, spec, width):
    """Values over time or across few categories; up to three series side by side."""
    label, series = spec["label"], _series(spec)
    if len(series) > 3:
        raise ChartError("columns: at most 3 series. Use lines, stack or a table")
    rows = _rows(ctx, spec, label, *[s["field"] for s in series])
    c, form = Canvas(ctx, width), spec.get("format", "int")
    height, top = spec.get("height", 158), 12.0
    colors = ctx.theme["categorical"]
    if len(series) > 1:
        top = _legend(c, [s["name"] for s in series], colors) + 12
    values = [row[s["field"]] or 0 for row in rows for s in series]
    reference = _reference(ctx, spec)
    marks = ticks(min(0, *values), max([0, *values] + ([reference[0]] if reference else [])))
    names = [ctx.label(row[label], spec.get("label_format")) for row in rows]
    texts = [[ctx.number(row[s["field"]], form) for s in series] for row in rows]
    direct = _columns_fit(c, spec, texts, len(series), width / len(rows))
    axis_names = [] if direct else [ctx.number(v, axis_format(form, marks)) for v in marks]
    left = max((c.measure(t, SMALL) for t in axis_names), default=0) + (7 if axis_names else 0)
    right = _reference_room(c, reference)
    bottom, span = top + height, (marks[-1] - marks[0]) or 1
    y_of = lambda v: bottom - (v - marks[0]) / span * height
    for mark, name in zip(marks, axis_names):
        c.line(left, y_of(mark), width - right, y_of(mark))
        c.text(left - 6, y_of(mark) + 2.6, name, size=SMALL, anchor="end", fill=ctx.theme["soft"])
    band = (width - left - right) / len(rows)
    thick = min(26, band * 0.68 / len(series))
    for index, row in enumerate(rows):
        start = left + band * (index + 0.5) - (thick * len(series) + 1.5 * (len(series) - 1)) / 2
        for number, item in enumerate(series):
            value = row[item["field"]] or 0
            strong = len(series) > 1 or _highlighted(spec, row, names[index], rows, item["field"])
            color = (colors[number] if len(series) > 1 else _tone(ctx, spec)) if strong else ctx.theme["context"]
            x, end = start + number * (thick + 1.5), y_of(value)
            c.bar(x, min(end, y_of(0)), thick, abs(end - y_of(0)), color, "top" if value >= 0 else "bottom")
            if direct:
                at = end - 4 if value >= 0 else end + 9.5
                if reference and abs(at - 2.5 - y_of(reference[0])) < 6.5:  # keep the number clear of the reference line
                    at = y_of(reference[0]) - 4 if value >= 0 and end > y_of(reference[0]) - 7 else at
                c.text(x + thick / 2, at, texts[index][number], size=SMALL,
                       weight=600 if strong else 400, anchor="middle")
    c.line(left, y_of(0), width - right, y_of(0), ctx.theme["soft"], 0.7)
    _draw_reference(c, reference, y_of, left, width - right)
    _x_labels(c, names, [left + band * (i + 0.5) for i in range(len(rows))], band, bottom)
    return c.svg(bottom + (24 if any(len(n) > 1 for n in names) else 16), spec["title"])


def _columns_fit(c, spec, texts, series_count, band) -> bool:
    slot = band * (0.68 if series_count > 1 else 0.96) / series_count
    fits = all(c.measure(t, SMALL, 600) <= slot for row in texts for t in row)
    return spec.get("labels", fits) and fits


def _series(spec) -> list[dict]:
    if "series" in spec:
        return spec["series"]
    return [{"field": spec["value"], "name": spec.get("value_label", "")}]


def _reference(ctx, spec):
    reference = spec.get("reference")
    if not reference:
        return None
    value = ctx.metric(reference["metric"])
    return value, reference["label"], ctx.number(value, reference.get("format", spec.get("format", "int")))


def _reference_room(c, reference) -> float:
    if not reference:
        return 0
    return max(c.measure(reference[1], SMALL, 600), c.measure(reference[2], SMALL, 600)) + 7


def _draw_reference(c, reference, y_of, left, right):
    if not reference:
        return
    y = y_of(reference[0])
    c.line(left, y, right, y, c.theme["ink"], 1, "4 3")
    c.text(right + 5, y - 1.5, reference[1], size=SMALL, weight=600)
    c.text(right + 5, y + 7.5, reference[2], size=SMALL, weight=600)


def _x_labels(c, names, centers, band, bottom):
    widest = max(c.measure(n, SMALL) for n in names)
    step = max(1, math.ceil((widest + 5) / band))
    if step > 1 and band * 2 > max(c.measure(w, SMALL) for n in names for w in n.split()) and all(len(n.split()) == 2 for n in names):
        rows = [n.split() for n in names]
        if max(c.measure(w, SMALL) for r in rows for w in r) + 3 <= band:
            for x, (first, second) in zip(centers, rows):
                c.text(x, bottom + 11, first, size=SMALL, anchor="middle", fill=c.theme["soft"])
                c.text(x, bottom + 20, second, size=SMALL, anchor="middle", fill=c.theme["soft"])
            return
    last = len(names) - 1
    for index, (x, name) in enumerate(zip(centers, names)):
        if (last - index) % step == 0:
            half = c.measure(name, SMALL) / 2
            c.text(min(max(x, half), c.width - half), bottom + 12, name, size=SMALL, anchor="middle", fill=c.theme["soft"])


# ---------------------------------------------------------------- lines
def lines(ctx, spec, width):
    """Change over time, one to four series, named at the line end."""
    label, series = spec["label"], _series(spec)
    if len(series) > 4:
        raise ChartError("lines: at most 4 series. Fold the rest into 'other' or split the chart")
    rows = _rows(ctx, spec, label, *[s["field"] for s in series])
    if len(rows) < 3:
        raise ChartError("lines: needs at least 3 points. Use columns or KPI cards")
    c, form, height, top = Canvas(ctx, width), spec.get("format", "int"), spec.get("height", 158), 12.0
    values = [row[s["field"]] for row in rows for s in series if row[s["field"]] is not None]
    reference = _reference(ctx, spec)
    low = min(values) if spec.get("zero") is False else min(0, *values)
    marks = ticks(low, max(values + ([reference[0]] if reference else [])))
    axis_names = [ctx.number(v, axis_format(form, marks)) for v in marks]
    left = max(c.measure(t, SMALL) for t in axis_names) + 7
    ends = [ctx.number(rows[-1][s["field"]], form) for s in series]
    names = [s["name"] for s in series]
    right = max([c.measure(n, SMALL, 600) for n in names] + [c.measure(t, LABEL, 600) for t in ends]) + 11
    right = max(right, _reference_room(c, reference))
    bottom, span = top + height, marks[-1] - marks[0]
    y_of = lambda v: bottom - (v - marks[0]) / span * height
    xs = [left + 5 + (width - left - right - 10) * i / (len(rows) - 1) for i in range(len(rows))]
    for mark, name in zip(marks, axis_names):
        c.line(left, y_of(mark), width - right, y_of(mark), ctx.theme["soft"] if mark == 0 else None, 0.7 if mark == 0 else 0.6)
        c.text(left - 6, y_of(mark) + 2.6, name, size=SMALL, anchor="end", fill=ctx.theme["soft"])
    _draw_reference(c, reference, y_of, left, width - right)
    anchors = []
    for number, item in enumerate(series):
        color = _tone(ctx, spec) if len(series) == 1 else ctx.theme["categorical"][number]
        points = [(x, y_of(row[item["field"]])) for x, row in zip(xs, rows) if row[item["field"]] is not None]
        if len(series) == 1:
            floor = y_of(max(marks[0], 0))
            area = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
            c.parts.append(f'<polygon points="{points[0][0]:.2f},{floor:.2f} {area} {points[-1][0]:.2f},{floor:.2f}" fill="{mix(color, "#FFFFFF", 0.9)}"/>')
        path = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        c.parts.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round"/>')
        c.parts.append(f'<circle cx="{points[-1][0]:.2f}" cy="{points[-1][1]:.2f}" r="3.4" fill="{color}" stroke="#FFFFFF" stroke-width="1.4"/>')
        anchors.append([points[-1][1], names[number], ends[number], color])
        if spec.get("mark") in ("max", "min") and len(series) == 1:
            _mark_extreme(c, spec, rows, item["field"], xs, y_of, form, color, left)
    _line_ends(c, anchors, width - right + 5, top, bottom, reference, y_of)
    _x_labels(c, [ctx.label(row[label], spec.get("label_format")) for row in rows], xs, xs[1] - xs[0], bottom)
    return c.svg(bottom + 17, spec["title"])


def _mark_extreme(c, spec, rows, field, xs, y_of, form, color, left):
    chosen = (max if spec["mark"] == "max" else min)((r[field], i) for i, r in enumerate(rows) if r[field] is not None)
    value, index = chosen
    if index == len(rows) - 1:
        return
    text = c.ctx.number(value, form)
    y = y_of(value)
    c.parts.append(f'<circle cx="{xs[index]:.2f}" cy="{y:.2f}" r="3.4" fill="{color}" stroke="#FFFFFF" stroke-width="1.4"/>')
    half = c.measure(text, LABEL, 600) / 2
    c.text(max(xs[index], left + half), y - 7 if spec["mark"] == "max" else y + 14, text, weight=600, anchor="middle")


def _line_ends(c, anchors, x, top, bottom, reference, y_of):
    anchors.sort()
    need = 20
    positions = [a[0] for a in anchors]
    if reference:
        positions = [p if abs(p - y_of(reference[0])) > 20 else p + (20 if p >= y_of(reference[0]) else -20) for p in positions]
    for _ in range(40):
        for i in range(1, len(positions)):
            gap = positions[i] - positions[i - 1]
            if gap < need:
                positions[i - 1] -= (need - gap) / 2
                positions[i] += (need - gap) / 2
        if positions:
            shift = max(0, top + 4 - positions[0]) - max(0, positions[-1] - bottom)
            positions = [p + shift for p in positions]
    for position, (y, name, value, color) in zip(positions, anchors):
        if abs(position - y) > 5:
            c.line(x - 5, y, x - 1, position, color, 0.8)
        if name:
            c.text(x + 1, position - 1.5, name, size=SMALL, weight=600)
            c.text(x + 1, position + 8, value, weight=600)
        else:
            c.text(x + 1, position + 3, value, weight=600)


# ---------------------------------------------------------------- stacked composition
def stack(ctx, spec, width):
    """Parts of a whole per row. mode 'share' (default) scales every row to 100 %, 'value' keeps size."""
    label, series = spec["label"], spec["series"]
    if len(series) > 5:
        raise ChartError("stack: at most 5 parts. Fold small parts into 'other'")
    rows = _rows(ctx, spec, label, *[s["field"] for s in series])
    c, share = Canvas(ctx, width), spec.get("mode", "share") == "share"
    colors = [ctx.theme["status"][s["tone"]] if s.get("tone") else ctx.theme["context"] if s.get("context")
              else ctx.theme["categorical"][i % 4] for i, s in enumerate(series)]
    y = _legend(c, [s["name"] for s in series], colors) + 2
    names = [ctx.label(row[label], spec.get("label_format")) for row in rows]
    left = min(max(c.measure(n) for n in names), width * 0.32) + 8
    totals = [sum(row[s["field"]] or 0 for s in series) for row in rows]
    if any((row[s["field"]] or 0) < 0 for row in rows for s in series):
        raise ChartError("stack: negative parts cannot be stacked. Use waterfall")
    form = spec.get("format", "int")
    total_texts = [] if share else [ctx.number(t, form) for t in totals]
    right = (max(c.measure(t, LABEL, 600) for t in total_texts) + 6) if total_texts else 0
    pitch, thick = spec.get("pitch", 24), 15
    for index, row in enumerate(rows):
        middle = y + pitch / 2
        for i, part in enumerate(lines_ := c.wrap(names[index], left - 6)):
            c.text(0, middle + 2.9 + (i - (len(lines_) - 1) / 2) * 9, part)
        x, whole = left, (totals[index] if share else max(totals)) or 1
        for item, color in zip(series, colors):
            value = row[item["field"]] or 0
            size = value / whole * (width - left - right)
            if size <= 0:
                continue
            c.rect(x, middle - thick / 2, max(size - 1.2, 0.4), thick, color)
            text = ctx.number(value / whole if share else value, "pct0" if share else form)
            if c.measure(text, SMALL, 600) + 7 <= size:
                c.text(x + (size - 1.2) / 2, middle + 2.7, text, size=SMALL, weight=600, anchor="middle", fill=ink_on(color))
            x += size
        if total_texts:
            c.text(x + 5, middle + 2.9, total_texts[index], weight=600)
        y += pitch
    return c.svg(y + 3, spec["title"])


# ---------------------------------------------------------------- waterfall
def waterfall(ctx, spec, width):
    """How a start value becomes an end value. `steps`: [{label, metric, kind: total|add|subtract}]."""
    c, form, height, top = Canvas(ctx, width), spec.get("format", "money0"), spec.get("height", 158), 14.0
    level, steps = 0, []
    for step in spec["steps"]:
        value = ctx.metric(step["metric"])
        if value is None:
            raise ChartError(f"waterfall: metric {step['metric']!r} has no value")
        kind = step.get("kind", "total")
        if kind == "total":
            if steps and abs(value - level) > max(0.01, abs(value) * 1e-6):
                raise ChartError(f"waterfall: steps add up to {level:.2f} but {step['label']!r} is {value:.2f}. A step is missing")
            steps.append((step["label"], 0, value, "total", value))
            level = value
        else:
            change = -value if kind == "subtract" else value
            steps.append((step["label"], level, level + change, "up" if change >= 0 else "down", change))
            level += change
    low, high = min(0, *[min(s[1], s[2]) for s in steps]), max(max(s[1], s[2]) for s in steps)
    y_of = lambda v: top + (high - v) / ((high - low) or 1) * height
    band = width / len(steps)
    thick = min(46, band * 0.66)
    depth = 1
    fill = {"total": ctx.theme["brand_ink"], "up": ctx.theme["status"]["good"], "down": ctx.theme["status"]["bad"]}
    for index, (name, start, end, kind, value) in enumerate(steps):
        x = band * (index + 0.5)
        a, b = sorted((y_of(start), y_of(end)))
        c.rect(x - thick / 2, a, thick, max(b - a, 0.8), fill[kind])
        text = ctx.number(value, form if kind == "total" or form.startswith("+") else "+" + form)
        if c.measure(text, SMALL, 600) > band - 3:
            raise ChartError(f"waterfall: {text!r} is wider than its column. Use format moneyc or fewer steps")
        c.text(x, a - 4, text, size=SMALL, weight=600, anchor="middle")
        parts = c.wrap(name, band - 4, SMALL, lines=3)
        depth = max(depth, len(parts))
        for i, part in enumerate(parts):
            c.text(x, y_of(low) + 12 + i * 9, part, size=SMALL, anchor="middle", fill=ctx.theme["ink"])
        if index < len(steps) - 1:
            c.line(x + thick / 2, y_of(end), x + band - thick / 2, y_of(end), ctx.theme["soft"], 0.6)
    c.line(0, y_of(0), width, y_of(0), ctx.theme["soft"], 0.7)
    return c.svg(y_of(low) + 8 + depth * 9, spec["title"])


# ---------------------------------------------------------------- heatmap
def heatmap(ctx, spec, width):
    """Two dimensions at once; one hue, darker means more. Every cell also prints its number."""
    row_field, column_field, value = spec["row"], spec["column"], spec["value"]
    data = _rows(ctx, spec, row_field, column_field, value)
    row_keys = list(dict.fromkeys(r[row_field] for r in data))
    column_keys = sorted({r[column_field] for r in data}, key=str) if spec.get("sort_columns", True) else list(dict.fromkeys(r[column_field] for r in data))
    cells = {(r[row_field], r[column_field]): r[value] for r in data}
    if len(cells) != len(data):
        raise ChartError("heatmap: more than one row per cell. Group the dataset by both fields")
    c, form = Canvas(ctx, width), spec.get("format", "int")
    names = {k: ctx.label(k, spec.get("row_format")) for k in row_keys}
    left = min(max(c.measure(n) for n in names.values()), width * 0.32) + 8
    cell, tall = (width - left) / len(column_keys), spec.get("pitch", 20)
    known = [v for v in cells.values() if v is not None]
    low, high = min(known), max(known)
    base = ctx.theme["status"][spec["tone"]] if spec.get("tone") else ctx.theme["brand_ink"]
    heads = [ctx.label(key, spec.get("column_format")) for key in column_keys]
    broken = any(c.measure(head, SMALL) > cell - 3 for head in heads)  # break all headings or none
    for i, head in enumerate(heads):
        for n, part in enumerate(head.split(" ", 1) if broken else [head]):
            if c.measure(part, SMALL) > cell - 1:
                raise ChartError(f"heatmap: heading {head!r} is wider than its column")
            c.text(left + cell * (i + 0.5), 8 + n * 8.5, part, size=SMALL, anchor="middle", fill=ctx.theme["soft"])
    y = 22.0
    for key in row_keys:
        for n, part in enumerate(parts := c.wrap(names[key], left - 6)):
            c.text(0, y + tall / 2 + 2.9 + (n - (len(parts) - 1) / 2) * 9, part)
        for i, column in enumerate(column_keys):
            number = cells.get((key, column))
            if number is None:
                c.rect(left + cell * i + 0.6, y + 0.6, cell - 1.2, tall - 1.2, "#F4F5F5")
                c.text(left + cell * (i + 0.5), y + tall / 2 + 2.8, "–", anchor="middle", fill=ctx.theme["soft"])
                continue
            fill = mix("#FFFFFF", base, 0.06 + 0.86 * ((number - low) / ((high - low) or 1)))
            text = ctx.number(number, form)
            if c.measure(text, LABEL, 500) > cell - 3:
                raise ChartError(f"heatmap: {text!r} does not fit its cell. Use a compact format or fewer columns")
            c.rect(left + cell * i + 0.6, y + 0.6, cell - 1.2, tall - 1.2, fill)
            ink = next((c for c in (ctx.theme["ink"], "#FFFFFF") if contrast(c, fill) >= 4.5), "#000000")
            c.text(left + cell * (i + 0.5), y + tall / 2 + 2.8, text, weight=500, anchor="middle", fill=ink)
        y += tall
    return c.svg(y + 3, spec["title"])


# ---------------------------------------------------------------- scatter
def scatter(ctx, spec, width):
    """Two measures per item with named quadrants, split at metrics `split_x` / `split_y`."""
    label, fx, fy = spec["label"], spec["x"], spec["y"]
    rows = _rows(ctx, spec, label, fx["field"], fy["field"])
    c, height, top = Canvas(ctx, width), spec.get("height", 200), 16.0
    x_marks = ticks(min(0, *[r[fx["field"]] for r in rows]), max(r[fx["field"]] for r in rows), 5)
    y_marks = ticks(min(0, *[r[fy["field"]] for r in rows]), max(r[fy["field"]] for r in rows))
    x_format, y_format = fx.get("format", "int"), fy.get("format", "int")
    y_names = [ctx.number(v, axis_format(y_format, y_marks)) for v in y_marks]
    left, right, bottom = max(c.measure(t, SMALL) for t in y_names) + 7, 8, top + height
    x_of = lambda v: left + (v - x_marks[0]) / (x_marks[-1] - x_marks[0]) * (width - left - right)
    y_of = lambda v: bottom - (v - y_marks[0]) / (y_marks[-1] - y_marks[0]) * height
    for mark, name in zip(y_marks, y_names):
        c.line(left, y_of(mark), width - right, y_of(mark))
        c.text(left - 6, y_of(mark) + 2.6, name, size=SMALL, anchor="end", fill=ctx.theme["soft"])
    for index, mark in enumerate(x_marks):
        anchor = "end" if index == len(x_marks) - 1 else "middle"
        c.text(x_of(mark) + (right if anchor == "end" else 0), bottom + 11, ctx.number(mark, axis_format(x_format, x_marks)), size=SMALL, anchor=anchor, fill=ctx.theme["soft"])
    c.text(left, 7, fy['name'], size=SMALL, weight=600)
    c.text(width - right, bottom + 22, fx['name'], size=SMALL, weight=600, anchor="end")
    taken = []
    if "split_x" in spec:
        sx, sy = x_of(ctx.metric(spec["split_x"])), y_of(ctx.metric(spec["split_y"]))
        c.line(sx, top, sx, bottom, ctx.theme["soft"], 0.9, "4 3")
        c.line(left, sy, width - right, sy, ctx.theme["soft"], 0.9, "4 3")
        taken += [(sx - 1, top, sx + 1, bottom), (left, sy - 1, width - right, sy + 1)]
        corners = [(left + 4, top + 9, "start"), (width - right - 3, top + 9, "end"), (left + 4, bottom - 5, "start"), (width - right - 3, bottom - 5, "end")]
        for text, (x, y, anchor) in zip(spec.get("quadrants", []), corners):
            size = c.measure(text, SMALL, 600)
            taken.append((x if anchor == "start" else x - size, y - 7, x + size if anchor == "start" else x, y + 2))
            c.text(x, y, text, size=SMALL, weight=600, anchor=anchor, fill=ctx.theme["soft"])
    color = _tone(ctx, spec)
    points = [(x_of(r[fx["field"]]), y_of(r[fy["field"]]), ctx.label(r[label]), r) for r in rows]
    taken += [(x - 4, y - 4, x + 4, y + 4) for x, y, _, _ in points]
    for x, y, name, row in points:
        strong = _highlighted(spec, row, name, rows, fy["field"])
        c.parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" fill="{color if strong else ctx.theme["context"]}" stroke="#FFFFFF" stroke-width="1.2"/>')
        size = c.measure(name, SMALL)
        for bx, by in ((x + 7, y + 2.6), (x - 7 - size, y + 2.6), (x - size / 2, y - 7), (x - size / 2, y + 13)):
            box = (bx, by - 7, bx + size, by + 2)
            free = all(box[2] < t[0] or box[0] > t[2] or box[3] < t[1] or box[1] > t[3] for t in taken)
            if free and box[0] >= left and box[2] <= width - 2 and box[1] >= top - 6 and box[3] <= bottom:
                taken.append(box)
                c.text(bx, by, name, size=SMALL, weight=600 if strong else 400)
                break
        else:
            raise ChartError(f"scatter: no room to name {name!r}. Reduce points, raise height, or filter the dataset")
    return c.svg(bottom + 26, spec["title"])


def sparkline(ctx, values, color) -> str:
    known = [v for v in values if v is not None]
    if len(known) < 3:
        return ""
    low, high = min(known), max(known)
    points = [(2 + 86 * i / (len(known) - 1), 16 - 13 * ((v - low) / ((high - low) or 1))) for i, v in enumerate(known)]
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return (f'<svg class="spark" viewBox="0 0 92 19" width="92pt" height="19pt" aria-hidden="true">'
            f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="1.3" stroke-linejoin="round"/>'
            f'<circle cx="{points[-1][0]:.1f}" cy="{points[-1][1]:.1f}" r="2.3" fill="{color}"/></svg>')


KINDS = {"bars": bars, "columns": columns, "lines": lines, "stack": stack, "waterfall": waterfall,
         "heatmap": heatmap, "scatter": scatter}


def draw(ctx, spec, width) -> str:
    if spec.get("kind") not in KINDS:
        raise ChartError(f"Unknown chart kind {spec.get('kind')!r}. Use: {', '.join(KINDS)}")
    try:
        return KINDS[spec["kind"]](ctx, spec, width)
    except KeyError as exc:
        raise ChartError(f"{spec['kind']} chart {spec.get('title', '')!r}: missing setting {exc}") from exc
