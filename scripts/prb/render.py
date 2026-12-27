"""Turn the report spec into one self-contained HTML file."""
from __future__ import annotations

import json
import re
from html import escape

from . import charts, data, fmt
from .context import Context, Num, SpecError
from .theme import ROOT, contrast, font_faces, mix

ICONS = {  # shape carries the state as well as colour, so it survives greyscale printing
    "up": '<path d="M4 .8 7.6 7H.4Z"/>', "down": '<path d="M4 7.2.4 1h7.2Z"/>', "flat": '<path d="M.6 3.2h6.8v1.6H.6Z"/>',
    "good": '<circle cx="4" cy="4" r="3.4"/>', "warn": '<path d="M4 .6 7.8 7.2H.2Z"/>', "bad": '<path d="M.9.9h6.2v6.2H.9Z"/>',
    "info": '<path d="M4 .3 7.7 4 4 7.7.3 4Z"/>',
}


def icon(name: str, color: str = "currentColor", size: float = 6.5) -> str:
    return f'<svg viewBox="0 0 8 8" width="{size}pt" height="{size}pt" fill="{color}" aria-hidden="true">{ICONS[name]}</svg>'


def need(block: dict, *fields):
    missing = [field for field in fields if field not in block]
    if missing:
        raise SpecError(f"{block.get('type', 'block')}: missing {', '.join(missing)}")


# ---------------------------------------------------------------- blocks
def render_section(ctx, block, width):
    need(block, "title")
    key = block.get("id") or "s" + str(len(ctx.toc) + 1)
    title = ctx.prose(block["title"], "section title")
    if block.get("toc", True):
        ctx.toc.append((key, title))
    lede = f'<p class="lede">{ctx.prose(block["lede"], "section lede")}</p>' if block.get("lede") else ""
    inner = render_blocks(ctx, block.get("blocks", []), width)
    css = ' class="new"' if block.get("new_page") else ""
    return f'<section{css} id="{escape(key)}"><h2>{title}</h2>{lede}{inner}</section>'


def render_summary(ctx, block, width):
    need(block, "headline", "findings")
    parts = [f'<h2 class="headline">{ctx.prose(block["headline"], "summary headline")}</h2>']
    if block.get("kpis"):
        parts.append(render_kpis(ctx, {"type": "kpis", "items": block["kpis"]}, width))
    findings = f'<div><h3 style="margin:0 0 8pt">{escape(ctx.t("findings"))}</h3>{_findings(ctx, block["findings"])}</div>'
    if block.get("decision"):
        text = "".join(f"<p>{ctx.prose(p, 'decision')}</p>" for p in _paragraphs(block["decision"]))
        findings = f'<div class="summary-grid">{findings}<aside class="panel"><h3>{escape(ctx.t("decision"))}</h3>{text}</aside></div>'
    css = ' class="new"' if block.get("new_page") else ""
    return f'<section{css}>{"".join(parts)}{findings}</section>'


def _paragraphs(value) -> list[str]:
    return value if isinstance(value, list) else [value]


def _findings(ctx, items) -> str:
    rows = []
    for index, item in enumerate(items, start=1):
        number = ctx.keep(Num(str(index)))
        text = f'<p>{ctx.prose(item["text"], "finding")}</p>' if item.get("text") else ""
        rows.append(f'<li><span class="no">{number}</span><div><b>{ctx.prose(item["title"], "finding title")}</b>{text}</div></li>')
    return f'<ol class="findings">{"".join(rows)}</ol>'


def render_findings(ctx, block, width):
    need(block, "items")
    return f'<div class="block">{_findings(ctx, block["items"])}</div>'


def render_kpis(ctx, block, width):
    need(block, "items")
    items = block["items"]
    per_row = block.get("per_row") or (len(items) if len(items) <= 4 else 3 if len(items) % 3 == 0 else 4)
    if per_row > 5:
        raise SpecError("kpis: at most 5 cards per row")
    cards = "".join(_kpi(ctx, item) for item in items)
    many = " many" if per_row > 4 or width < 300 else ""
    return f'<div class="block kpis{many}" style="grid-template-columns:repeat({per_row},1fr)">{cards}</div>'


def _kpi(ctx, item) -> str:
    if "metric" not in item:
        raise SpecError("kpi: missing metric")
    name = item["metric"]
    label = item.get("label") or ctx.spec["metrics"][name].get("label")
    if not label:
        raise SpecError(f"kpi {name}: needs a label")
    parts = [f'<div class="name">{ctx.prose(label, "kpi label")}</div>',
             f'<div class="value">{_big_number(ctx.put_metric(name, item.get("format")))}</div>']
    color = ctx.theme["soft"]
    if item.get("compare"):
        parts.append(_delta(ctx, name, item["compare"]))
    if item.get("spark"):
        rows = ctx.rows(item["spark"]["data"])
        parts.append(charts.sparkline(ctx, [row[item["spark"]["field"]] for row in rows if not row.get("_other")], ctx.theme["brand_ink"] or color))
    if item.get("explain"):
        parts.append(f'<p class="explain">{ctx.prose(item["explain"], "kpi explain")}</p>')
    return f'<div class="kpi">{"".join(parts)}</div>'


def _big_number(text: str) -> str:
    """Set the unit smaller than the figure: the eye should land on the number."""
    number, space, unit = text.partition(fmt.NBSP)
    return f"{escape(number)}<small>{space}{escape(unit)}</small>" if unit else escape(text)


def _delta(ctx, name, compare) -> str:
    """`good` says which direction is good news: up, down or none."""
    now, then = ctx.metric(name), ctx.metric(compare["metric"])
    mode, good = compare.get("mode", "pct"), compare.get("good")
    if good not in ("up", "down", "none"):
        raise SpecError(f"kpi {name}: compare.good must be up, down or none")
    if now is None or then is None or (mode == "pct" and then == 0):
        change, shown = None, ctx.put(None, "text")
    elif mode == "pct":
        change = (now - then) / abs(then)
        shown = ctx.put(change, "+pct1")
    else:
        change = now - then
        shown = ctx.put(change, "+pp1" if mode == "pp" else "+" + ctx.metric_format(name).lstrip("+"))
    direction = "flat" if not change or not re.search(r"[1-9]", shown) else "up" if change > 0 else "down"
    state = "flat" if direction == "flat" or good == "none" else "good" if direction == good else "bad"
    return f'<div class="delta {state}">{icon(direction)}{escape(shown)}<small>{ctx.prose(compare["label"], "kpi compare")}</small></div>'


def _figure_head(ctx, block, kind) -> str:
    ctx.counters[kind] += 1
    number = ctx.keep(Num(str(ctx.counters[kind])))
    sub = f'{escape(ctx.t(kind))} {number}' + (f'. {ctx.prose(block["subtitle"], kind + " subtitle")}' if block.get("subtitle") else "")
    if not block.get("subtitle"):
        ctx.warn(f"{kind} {number}: no subtitle. Say what is measured, its unit and period")
    return f'<div class="fig-title">{ctx.prose(block["title"], kind + " title")}</div><div class="fig-sub">{sub}</div>'


def _figure_foot(ctx, block, names) -> str:
    read = f'<p class="read"><b>{escape(ctx.t("how_to_read"))}:</b> {ctx.prose(block["read"], "how to read")}</p>' if block.get("read") else ""
    if block.get("source"):
        source = ctx.prose(block["source"], "source")
    else:
        source = escape(", ".join(dict.fromkeys(label for name in names for label in _lineage(ctx, name))))
    return read + (f'<p class="src">{escape(ctx.t("source"))}: {source}</p>' if source else "")


def _lineage(ctx, name) -> list[str]:
    if name in ctx.sources:
        return [ctx.keep(Num(ctx.sources[name]["label"]))]
    item = ctx.spec.get("datasets", {}).get(name) or ctx.spec.get("metrics", {}).get(name) or {}
    if "from" in item:
        return _lineage(ctx, item["from"])
    if "rows" in item:
        return [ctx.declared(item.get("label", ""))] if item.get("label") else []
    known = [n for n in re.findall(r"[A-Za-z_]\w*", item.get("calc", "")) if n in ctx.spec.get("metrics", {})]
    return [label for n in known for label in _lineage(ctx, n)]


def render_chart(ctx, block, width):
    need(block, "kind", "title")
    if not block.get("read"):
        ctx.warn(f"chart {block['title'][:50]!r}: no 'read' line for non-specialists")
    head = _figure_head(ctx, block, "chart")
    svg = charts.draw(ctx, {**block, "title": re.sub(r"\{\{.*?\}\}|\[\[|\]\]|\*", "", block["title"])}, width)
    names = [block["data"]] if "data" in block else [step["metric"] for step in block.get("steps", [])]
    return f'<figure class="block">{head}{svg}{_figure_foot(ctx, block, names)}</figure>'


# ---------------------------------------------------------------- tables
def render_table(ctx, block, width):
    need(block, "title", "data", "columns")
    rows = ctx.rows(block["data"])
    for column in block["columns"]:
        if rows and column["field"] not in rows[0]:
            raise SpecError(f"table: no column {column['field']!r} in {block['data']!r}. Columns: {', '.join(rows[0])}")
    head = _figure_head(ctx, block, "table")
    cells = "".join(f'<th class="{_align(c)}{" heat" if c.get("style") == "heat" else ""}"{_col_width(c)}>{ctx.prose(c["label"], "table header")}</th>' for c in block["columns"])
    ranges = {c["field"]: _range(rows, c["field"]) for c in block["columns"] if c.get("style") in ("bar", "heat")}
    body = "".join("<tr>" + "".join(_cell(ctx, c, row, i == 0, ranges) for i, c in enumerate(block["columns"])) + "</tr>" for row in rows)
    if block.get("total"):
        body += '<tr class="total">' + "".join(_total(ctx, c, block["total"], rows, i == 0) for i, c in enumerate(block["columns"])) + "</tr>"
    keys = "".join(_threshold_key(ctx, c) for c in block["columns"] if c.get("style") == "state")
    return (f'<div class="block tablewrap"><div class="tablehead">{head}</div><table><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table>'
            f'{keys}{_figure_foot(ctx, block, [block["data"]])}</div>')


def _align(column) -> str:
    return "num" if column.get("format", "text") not in ("text", "date", "month", "monthlong", "datelong", "weekday") else ""


def _col_width(column) -> str:
    return f' style="width:{float(column["width"])}%"' if column.get("width") else ""


def _range(rows, field):
    values = [row[field] for row in rows if row[field] is not None and not row.get("_other")]
    return (min(values), max(values)) if values else (0, 0)


def state_of(value, column) -> str | None:
    """Thresholds: {"good": 0.05, "bad": 0.10}. If good < bad, low values are good."""
    if value is None:
        return None
    good, bad = column["good"], column["bad"]
    if good == bad:
        raise SpecError(f"table column {column['field']}: good and bad limits are equal")
    if good < bad:
        return "good" if value <= good else "bad" if value >= bad else "warn"
    return "good" if value >= good else "bad" if value <= bad else "warn"


def _cell(ctx, column, row, first, ranges) -> str:
    value, form, style = row[column["field"]], column.get("format", "text"), column.get("style")
    if form in ("text", "weekday") or _align(column) == "":
        return f'<td class="{"first" if first else ""}">{escape(ctx.label(value, None if form == "text" else form))}</td>'
    text = escape(ctx.put(value, form))
    if style == "state" and value is not None:
        state = state_of(value, column)
        return f'<td class="num"><span class="state {state}">{icon(state, size=5.5)}{text}</span></td>'
    if style == "delta" and value:
        direction = "up" if value > 0 else "down"
        state = {"up": "good", "down": "bad"}[direction] if column.get("good") == "up" else {"up": "bad", "down": "good"}[direction]
        return f'<td class="num {state}">{icon(direction, size=5)} {text}</td>'
    if style == "bar" and value is not None:
        top = max(abs(v) for v in ranges[column["field"]]) or 1
        size = min(100, abs(value) / top * 100)
        fill = f";background:{ctx.theme['status']['bad']}" if value < 0 else ""
        return f'<td class="num"><div class="barcell"><span class="track"><i style="width:{size:.1f}%{fill}"></i></span><span>{text}</span></div></td>'
    if style == "heat" and value is not None:
        low, high = ranges[column["field"]]
        share = min(1, max(0, (value - low) / ((high - low) or 1)))
        base = ctx.theme["status"][column["tone"]] if column.get("tone") else ctx.theme["brand_ink"]
        fill = mix("#FFFFFF", base, 0.04 + 0.34 * share)
        ink = ctx.theme["ink"]
        if contrast(ink, fill) < 4.5:
            ink = "#000000"
        return f'<td class="num heat" style="background:{fill};color:{ink}">{text}</td>'
    return f'<td class="num">{text}</td>'


def _total(ctx, column, total, rows, first) -> str:
    """total: {column: 'sum' | metric name | text}. Ratios must come from a metric, never from a sum."""
    rule = total.get(column["field"])
    css = _align(column) + (" heat" if column.get("style") == "heat" else "")
    if rule is None:
        return "<td>" + (escape(ctx.t("total")) if first else "") + "</td>"
    if rule == "sum":
        if column.get("format", "").startswith("pct") and column.get("sum_ok") is not True:
            raise SpecError(f"table total: {column['field']!r} is a ratio. Name a metric that calculates it from totals")
        return f'<td class="{css}">{escape(ctx.put(data.aggregate(rows, "sum:" + column["field"]), column["format"]))}</td>'
    if rule in ctx.metrics:
        return f'<td class="{css}">{escape(ctx.put_metric(rule, column.get("format")))}</td>'
    return f'<td>{ctx.prose(rule, "table total")}</td>'


def _threshold_key(ctx, column) -> str:
    form = charts.axis_format(column["format"], [column["good"], column["bad"]])
    if column["format"].startswith("num") and all(float(column[k]).is_integer() for k in ("good", "bad")):
        form = "int"
    good, bad = ctx.put(column["good"], form), ctx.put(column["bad"], form)
    low_good = column["good"] < column["bad"]
    below, above = ctx.t("and_below"), ctx.t("and_above")
    ends = [("good", good, below if low_good else above), ("bad", bad, above if low_good else below)]
    parts = [f'<span class="good">{icon("good")}</span>{ends[0][1]} {ends[0][2]}: {ctx.t("good")}',
             f'<span class="warn">{icon("warn")}</span>{ctx.t("warn")}',
             f'<span class="bad">{icon("bad")}</span>{ends[1][1]} {ends[1][2]}: {ctx.t("bad")}']
    label = ctx.prose(column["label"], "table header")
    return f'<div class="key"><b>{label}</b>{"".join(f"<span>{p}</span>" for p in parts)}</div>'


# ---------------------------------------------------------------- prose blocks
def render_text(ctx, block, width):
    head = f'<h3>{ctx.prose(block["title"], "text title")}</h3>' if block.get("title") else ""
    return f'<div class="block">{head}{"".join(f"<p>{ctx.prose(p, 'text')}</p>" for p in _paragraphs(block["text"]))}</div>'


def render_list(ctx, block, width):
    head = f'<h3>{ctx.prose(block["title"], "list title")}</h3>' if block.get("title") else ""
    return f'<div class="block">{head}<ul class="list">{"".join(f"<li>{ctx.prose(i, 'list')}</li>" for i in block["items"])}</ul></div>'


def render_callout(ctx, block, width):
    need(block, "title", "text")
    tone = block.get("tone", "info")
    if tone not in ("info", "good", "warn", "bad"):
        raise SpecError("callout: tone must be info, good, warn or bad")
    color = ctx.theme["brand_ink"] if tone == "info" else ctx.theme["status"][tone]
    return (f'<div class="block callout {tone}"><b>{icon(tone, color, 8)}<span>{ctx.prose(block["title"], "callout title")}</span></b>'
            f'<p>{ctx.prose(block["text"], "callout")}</p></div>')


def render_actions(ctx, block, width):
    need(block, "items")
    rows = []
    for item in block["items"]:
        for field in ("do", "owner", "due"):
            if not item.get(field):
                raise SpecError(f"actions: every action needs 'do', 'owner' and 'due' ({item.get('do', item)!r})")
        level = item.get("priority", "medium")
        if level not in ("high", "medium", "low"):
            raise SpecError("actions: priority must be high, medium or low")
        if not item.get("measure"):
            ctx.warn(f"action {item['do'][:40]!r}: no 'measure', so nobody can tell whether it worked")
        shape, color = {"high": ("bad", ctx.theme["status"]["bad"]), "medium": ("warn", ctx.theme["status"]["warn"]),
                        "low": ("good", ctx.theme["soft"])}[level]
        facts = "".join(f'<div><dt>{escape(ctx.t(k))}</dt><dd>{ctx.prose(item[k], "action " + k)}</dd></div>'
                        for k in ("owner", "due", "impact", "measure") if item.get(k))
        why = f'<p>{ctx.prose(item["why"], "action why")}</p>' if item.get("why") else ""
        rows.append(f'<div class="action"><div class="prio">{icon(shape, color)}{escape(ctx.t(level))}</div>'
                    f'<div><b>{ctx.prose(item["do"], "action")}</b>{why}</div><dl>{facts}</dl></div>')
    return f'<div class="block actions">{"".join(rows)}</div>'


def render_columns(ctx, block, width):
    need(block, "columns")
    if len(block["columns"]) != 2:
        raise SpecError("columns: exactly two columns fit an A4 page")
    inner = "".join(f"<div>{render_blocks(ctx, blocks, charts.HALF_WIDTH)}</div>" for blocks in block["columns"])
    return f'<div class="block cols" style="grid-template-columns:1fr 1fr">{inner}</div>'


def render_terms(ctx, block, width):
    need(block, "items")
    rows = "".join(f'<div><dt>{ctx.prose(i["term"], "term")}</dt><dd>{ctx.prose(i["text"], "term")}</dd></div>' for i in block["items"])
    head = f'<h3>{ctx.prose(block["title"], "terms title")}</h3>' if block.get("title") else ""
    return f'<div class="block">{head}<dl class="terms">{rows}</dl></div>'


def render_toc(ctx, block, width):
    return "<!--TOC-->"


def render_method(ctx, block, width):
    """Data and method page, written from the spec itself so it cannot drift from what was done."""
    ctx.wants_method = block
    return "<!--METHOD-->"


def _toc_html(ctx) -> str:
    rows = "".join(f'<a href="#{escape(k)}"><span>{t}</span><span>{ctx.keep(Num(str(ctx.pages.get(k, "0"))))}</span></a>' for k, t in ctx.toc)
    return f'<div class="block toc"><h3 style="margin-top:0">{escape(ctx.t("contents"))}</h3>{rows}</div>'


def _method_html(ctx) -> str:
    block = ctx.wants_method
    rows = []
    for source in ctx.sources.values():
        dates = [v for row in source["rows"] for v in row.values() if isinstance(v, fmt.dt.date)]
        period = f"{ctx.put(min(dates), 'date')} – {ctx.put(max(dates), 'date')}" if dates else "–"
        rows.append(f'<tr><td class="first">{escape(ctx.declared(source["label"]))}</td><td>{escape(ctx.declared(source["path"].name))}</td>'
                    f'<td class="num">{ctx.put(len(source["rows"]), "int")}</td><td class="num">{escape(period)}</td></tr>')
    head = "".join(f'<th class="{c}">{escape(ctx.t(k))}</th>' for k, c in (("used_for", ""), ("file", ""), ("rows", "num"), ("period", "num")))
    html = [f"<p>{escape(ctx.t('method_note'))}</p>"] if ctx.sources else []
    html += [f"<p>{ctx.prose(p, 'method')}</p>" for p in _paragraphs(block.get("text", []))]
    if rows:
        html.append(f'<table class="block"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>')
    defined = [(m.get("label", n), m["define"]) for n, m in ctx.spec.get("metrics", {}).items() if m.get("define")]
    if defined:
        items = "".join(f'<div><dt>{ctx.prose(a, "metric label")}</dt><dd>{ctx.prose(b, "metric define")}</dd></div>' for a, b in defined)
        html.append(f'<h3>{escape(ctx.t("definitions"))}</h3><dl class="terms block">{items}</dl>')
    typed = [(ctx.put_metric(n), m["why"]) for n, m in ctx.spec.get("metrics", {}).items() if "value" in m]
    typed += ctx.assumptions
    if typed:
        items = "".join(f"<div><dt>{escape(ctx.declared(a))}</dt><dd>{escape(ctx.declared(b))}</dd></div>" for a, b in typed)
        html.append(f'<h3>{escape(ctx.t("assumptions"))}</h3><dl class="terms">{items}</dl>')
    css = ' class="new"' if block.get("new_page", True) else ""
    return f'<section{css} id="method"><h2>{escape(ctx.t("method"))}</h2>{"".join(html)}</section>'


BLOCKS = {"section": render_section, "summary": render_summary, "kpis": render_kpis, "chart": render_chart,
          "table": render_table, "text": render_text, "list": render_list, "callout": render_callout,
          "findings": render_findings, "actions": render_actions, "columns": render_columns, "terms": render_terms,
          "toc": render_toc, "method": render_method,
          "pagebreak": lambda ctx, block, width: '<div style="break-after:page"></div>'}


# Accepted settings. A misspelt one would otherwise be ignored without a word.
_FIGURE = "title subtitle read source"
SETTINGS = {
    "section": "title lede blocks new_page toc id", "summary": "headline kpis findings decision new_page", "kpis": "items per_row",
    "findings": "items", "table": _FIGURE + " data columns total", "text": "title text", "list": "title items",
    "callout": "title text tone", "actions": "items", "columns": "columns", "terms": "title items", "toc": "", "pagebreak": "",
    "method": "text new_page",
    "bars": "data label value label_format format share target target_label pitch highlight tone",
    "columns chart": "data label value value_label series label_format format height labels reference highlight tone",
    "lines": "data label value value_label series label_format format height reference mark zero tone",
    "stack": "data label series label_format format mode pitch", "waterfall": "steps format height",
    "heatmap": "data row column value row_format column_format format pitch tone sort_columns",
    "scatter": "data label x y split_x split_y quadrants height highlight tone",
}


def check_settings(ctx, block):
    kind = block["type"]
    if kind == "chart":
        chart = block.get("kind", "")
        allowed = f'{_FIGURE} kind {SETTINGS.get("columns chart" if chart == "columns" else chart, "")}'
    else:
        allowed = SETTINGS.get(kind, "")
    unknown = set(block) - set(allowed.split()) - {"type"}
    if unknown:
        ctx.warn(f"{kind} {str(block.get('title', ''))[:40]!r}: unknown setting {', '.join(sorted(unknown))} was ignored")


def render_blocks(ctx, blocks, width) -> str:
    out = []
    for block in blocks:
        if block.get("type") not in BLOCKS:
            raise SpecError(f"Unknown block type {block.get('type')!r}. Use: {', '.join(BLOCKS)}")
        check_settings(ctx, block)
        out.append(BLOCKS[block["type"]](ctx, block, width))
    return "".join(out)


# ---------------------------------------------------------------- cover and document
def _cover(ctx, meta) -> str:
    cover = ctx.spec.get("cover") or {}
    if cover is False or ctx.spec.get("cover") is False:
        return ""
    org = f'<img src="{ctx.theme["logo"]}" alt="{escape(meta["org"])}">' if ctx.theme["logo"] else escape(ctx.declared(meta["org"]))
    facts = [(ctx.t("period"), meta.get("period")), (ctx.t("date"), ctx.put(meta["date"], "datelong")), (ctx.t("prepared"), meta.get("author"))]
    facts = "".join(f"<div><dt>{escape(k)}</dt><dd>{escape(ctx.declared(v))}</dd></div>" for k, v in facts if v)
    answer = f'<p class="cover-answer">{ctx.prose(cover["answer"], "cover answer")}</p>' if cover.get("answer") else "<span></span>"
    print_ = _fingerprint(ctx, cover["series"]) if cover.get("series") else ""
    sub = f'<p class="sub">{escape(ctx.declared(meta["subtitle"]))}</p>' if meta.get("subtitle") else ""
    return (f'<div class="cover"><div class="cover-top"><div class="cover-org">{org}</div><h1>{escape(ctx.declared(meta["title"]))}</h1>{sub}{print_}</div>'
            f'<div class="cover-bottom">{answer}<dl>{facts}</dl></div></div>')


def _fingerprint(ctx, series) -> str:
    """The report's own data drawn edge to edge: one bar per period, the peak named."""
    rows = [r for r in ctx.rows(series["data"]) if r[series["field"]] is not None]
    values = [r[series["field"]] for r in rows]
    if len(values) < 8:
        raise SpecError("cover.series: needs at least 8 points (days or weeks work well)")
    width, height, top = 595.3, 150.0, max(values) or 1
    brand, ink = ctx.theme["brand"], ctx.theme["on_brand"]
    band = width / len(values)
    peak = values.index(max(values))
    bars = "".join(f'<rect x="{i * band:.2f}" y="{height - v / top * 112:.2f}" width="{band * .72:.2f}" height="{v / top * 112:.2f}" '
                   f'fill="{ink if i == peak else mix(brand, ink, .3)}"/>' for i, v in enumerate(values))
    text = f'{ctx.label(rows[peak][series["label"]], series.get("label_format"))}: {ctx.put(values[peak], series.get("format", "int"))} {series.get("unit", "")}'.strip()
    x = peak * band
    anchor, tx = ("end", x + band * .72) if x > width * .6 else ("start", x)
    tx = min(max(tx, 51), width - 51)
    label = f'<text x="{tx:.1f}" y="{height - 119:.1f}" font-size="9.5" font-weight="600" text-anchor="{anchor}" fill="{ink}">{escape(text)}</text>'
    return f'<svg class="print" viewBox="0 0 {width} {height}" width="210mm" height="{height}pt" role="img" aria-label="{escape(text)}">{bars}{label}</svg>'


def _css_string(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def document(ctx: Context) -> str:
    meta = ctx.spec["meta"]
    for field in ("title", "org", "date"):
        if not meta.get(field):
            raise SpecError(f"meta.{field} is required")
    ctx.toc, ctx.wants_method = [], None
    cover = _cover(ctx, meta)
    body = render_blocks(ctx, ctx.spec.get("blocks", []), charts.FULL_WIDTH)
    if ctx.wants_method is not None:
        ctx.toc.append(("method", escape(ctx.t("method"))))
        body = body.replace("<!--METHOD-->", _method_html(ctx))
    elif ctx.sources:
        ctx.warn("no 'method' block: readers cannot see where the numbers come from")
    ctx.toc.sort(key=lambda row: body.find(f'id="{escape(row[0])}"'))
    body = body.replace("<!--TOC-->", _toc_html(ctx))
    theme = ctx.theme
    tokens_ = {"brand": theme["brand"], "brand-ink": theme["brand_ink"], "on-brand": theme["on_brand"], "ink": theme["ink"],
               "soft": theme["soft"], "line": theme["line"], "tint": theme["tint"], "c1": theme["categorical"][0],
               **theme["status"], **{f"{k}-tint": v for k, v in theme["status_tint"].items()},
               "heading": f"'{theme['fonts']['heading']['family']}'", "body": f"'{theme['fonts']['body']['family']}'",
               "org": _css_string(meta["org"]), "running": _css_string(meta["title"]),
               "footer": _css_string(meta.get("footer", meta.get("period", "")))}
    root = ":root{" + "".join(f"--{k}:{v};" for k, v in tokens_.items()) + "}"
    css = (ROOT / "assets" / "report.css").read_text(encoding="utf-8")
    probe = (ROOT / "assets" / "probe.js").read_text(encoding="utf-8")
    return (f'<!doctype html><html lang="{ctx.locale}"><head><meta charset="utf-8"><title>{escape(meta["title"])}</title>'
            f"<style>{font_faces(theme)}\n{root}\n{css}</style></head><body>{cover}<main>{body}</main><script>{probe}</script></body></html>")
