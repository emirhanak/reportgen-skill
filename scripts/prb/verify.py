"""Second opinion on every number: recalculated with pandas straight from the files, sharing no
aggregation code with data.py, then compared. Also audits which numbers actually reached the PDF."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from . import data
from .context import tokens


def _to_number(column: pd.Series, locale: str) -> pd.Series:
    if pd.api.types.is_numeric_dtype(column):
        return column.astype(float)
    text = column.astype("string").str.replace("\u00a0", "", regex=False).str.replace("\u2212", "-", regex=False).str.strip()
    percent, negative = text.str.contains("%", na=False), text.str.fullmatch(r"\(.*\)", na=False)
    text = text.str.replace(r"(?i)[^\d.,+-]", "", regex=True).replace({"": pd.NA, "-": pd.NA})
    if locale == "auto":
        locale = "tr" if text.str.contains(r",\d{1,2}$|\.\d{3},|\.\d{3}\.", na=False).any() else "en"
    text = text.str.replace(".", "", regex=False).str.replace(",", ".", regex=False) if locale == "tr" else text.str.replace(",", "", regex=False)
    number = pd.to_numeric(text).astype(float)
    return number.where(~percent, number / 100).where(~negative, -number)


def _to_date(column: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(column):
        return column.dt.normalize()
    text = column.astype("string").str.strip().replace("", pd.NA)
    iso = text.str.match(r"\d{4}-", na=False)
    parsed = pd.to_datetime(text.where(iso).str[:10], format="%Y-%m-%d", errors="coerce")
    return parsed.fillna(pd.to_datetime(text.where(~iso).str.extract(r"^(\d{1,2}[./]\d{1,2}[./]\d{4})")[0].str.replace("/", ".", regex=False), format="%d.%m.%Y", errors="coerce"))


def _load(spec: dict, base: Path) -> pd.DataFrame:
    path = base / spec["file"]
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        frame = pd.read_excel(path, sheet_name=spec.get("sheet") or 0).dropna(how="all")
    elif path.suffix.lower() == ".json":
        frame = pd.read_json(path, dtype=False, convert_dates=False)
    else:
        try:
            frame = pd.read_csv(path, sep=None, engine="python", dtype=str, keep_default_na=False, encoding="utf-8-sig")
        except UnicodeDecodeError:
            frame = pd.read_csv(path, sep=None, engine="python", dtype=str, keep_default_na=False, encoding="cp1254")
    frame.columns = [str(name).strip() for name in frame.columns]
    for field in frame.columns:
        kind = spec.get("types", {}).get(field, "text")
        if kind == "number":
            frame[field] = _to_number(frame[field], spec.get("number_locale", "auto"))
        elif kind == "date":
            frame[field] = _to_date(frame[field])
        else:
            frame[field] = frame[field].astype("object").where(frame[field].notna(), "").astype(str).str.strip()
    return _calculate(frame.reset_index(drop=True), spec.get("derive", {}))


def _calculate(frame: pd.DataFrame, expressions: dict) -> pd.DataFrame:
    for field, expression in expressions.items():
        if re.search(r"\b(min|max|round|abs)\s*\(", expression):
            rows = [{k: None if pd.isna(v) else v for k, v in row.items()} for row in frame.to_dict("records")]
            values = [data.calc(expression, row) for row in rows]
        else:
            values = frame.eval(expression, engine="python")
        frame = frame.assign(**{field: pd.Series(values, index=frame.index, dtype=float).replace([float("inf"), float("-inf")], float("nan"))})
    return frame


def _filter(frame: pd.DataFrame, where) -> pd.DataFrame:
    for field, op, *rest in where or []:
        column = frame[field]
        dated = pd.api.types.is_datetime64_any_dtype(column)
        cast = (lambda v: _to_date(pd.Series([v]))[0]) if dated else (lambda v: v)
        blank = column.isna() | (column.astype(str) == "")
        value = rest[0] if rest else None
        if op == "empty":
            mask = blank
        elif op == "notempty":
            mask = ~blank
        elif op == "in":
            mask = column.isin([cast(v) for v in value])
        elif op == "contains":
            mask = column.astype(str).map(lambda t, needle=str(value).casefold(): needle in t.casefold())
        elif op == "between":
            mask = column.between(cast(value[0]), cast(value[1]))
        else:
            mask = {"=": column.eq, "!=": column.ne, ">": column.gt, ">=": column.ge, "<": column.lt, "<=": column.le}[op](cast(value))
        frame = frame[mask]
    return frame


def _aggregate(frame: pd.DataFrame, agg) -> float:
    if isinstance(agg, dict):
        return _aggregate(_filter(frame, agg.get("where")), agg["fn"])
    if agg == "count":
        return float(len(frame))
    name, field = agg.split(":", 1)
    column = frame[field].replace("", pd.NA).dropna()
    if name == "distinct":
        return float(column.nunique())
    if name == "sum":
        return float(column.sum())
    if not len(column):
        return float("nan")
    value = getattr(column, {"avg": "mean"}.get(name, name))()
    return value if isinstance(value, pd.Timestamp) else float(value)  # first and last date of a period


def _keys(frame: pd.DataFrame, key: str) -> pd.Series:
    part, _, field = key.rpartition(":")
    column = frame[field]
    if not part:
        return column
    if part == "week":
        return (column - pd.to_timedelta(column.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d")
    if part == "quarter":
        return column.dt.year.astype(str) + "-Q" + column.dt.quarter.astype(str)
    if part == "weekday":
        return column.dt.weekday
    return column.dt.strftime({"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}[part])


def _dataset(frame: pd.DataFrame, item: dict) -> pd.DataFrame:
    frame = _filter(frame, item.get("where"))
    if not item.get("group"):
        result = frame
        if item.get("sort"):
            result = result.sort_values(item["sort"].lstrip("-"), ascending=not item["sort"].startswith("-"), kind="stable")
        return result.head(item["limit"]) if item.get("limit") else result
    keys = [item["group"]] if isinstance(item["group"], str) else item["group"]
    names = [key.rpartition(":")[0] or key for key in keys]
    labels = pd.DataFrame({name: _keys(frame, key) for name, key in zip(names, keys)})
    groups = labels.fillna("\0").groupby(names, sort=False).indices
    order = sorted(groups, key=lambda key: groups[key][0])

    def summarise(positions, head):
        part = frame.iloc[positions]
        return {**head, **{name: _aggregate(part, agg) for name, agg in item.get("agg", {}).items()}}

    table = pd.DataFrame([summarise(groups[key], dict(zip(names, key if isinstance(key, tuple) else (key,)))) for key in order])
    table["_group"] = order
    table = _calculate(table, item.get("calc", {}))
    if item.get("sort"):
        table = table.sort_values(item["sort"].lstrip("-"), ascending=not item["sort"].startswith("-"), kind="stable", na_position="last")
    if item.get("limit") and len(table) > item["limit"]:
        rest = table.iloc[item["limit"]:]
        table = table.head(item["limit"])
        if item.get("other"):
            positions = sorted(p for key in rest["_group"] for p in groups[key])
            tail = _calculate(pd.DataFrame([summarise(positions, {names[0]: item["other"]})]), item.get("calc", {}))
            table = pd.concat([table, tail], ignore_index=True)
    return table.drop(columns="_group").reset_index(drop=True)


def _same(a, b) -> bool:
    a = None if a is None or (isinstance(a, float) and a != a) or a == "" else a
    b = None if b is None or b is pd.NaT or (isinstance(b, float) and b != b) or b in ("", "\0") else b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= max(1e-6, abs(a) * 1e-9)
    if hasattr(a, "isoformat"):
        return a.isoformat()[:10] == str(b)[:10]
    return str(a) == str(b)


def recalculate(spec: dict, base: Path, resolved: dict) -> dict:
    """Return {'compared': n, 'problems': [...]}: every dataset cell and every metric, both ways."""
    problems, compared, frames, metrics = [], 0, {}, {}
    for name, item in spec.get("sources", {}).items():
        frames[name] = _load(item, base)
        if len(frames[name]) != len(resolved["sources"][name]["rows"]):
            problems.append(f"source {name}: {len(resolved['sources'][name]['rows'])} rows, second reading found {len(frames[name])}")
    for name, item in spec.get("datasets", {}).items():
        frames[name] = pd.DataFrame(item["rows"]) if "rows" in item else _dataset(frames[item["from"]], item)
        first, second = resolved["datasets"][name], frames[name]
        if len(first) != len(second):
            problems.append(f"dataset {name}: {len(first)} rows, second method found {len(second)}")
            continue
        columns = [c for c in (first[0] if first else []) if not c.startswith("_")]
        for index, row in enumerate(first):
            for column in columns:
                compared += 1
                if not _same(row[column], second.iloc[index][column]):
                    problems.append(f"dataset {name} row {index + 1} {column}: {row[column]!r}, second method {second.iloc[index][column]!r}")
        problems += _reconcile(name, item, spec, frames, first)
    for name, item in spec.get("metrics", {}).items():
        metrics[name] = _metric(item, frames, metrics)
        compared += 1
        if not _same(resolved["metrics"][name], metrics[name]):
            problems.append(f"metric {name}: {resolved['metrics'][name]!r}, second method {metrics[name]!r}")
    for check in spec.get("checks", []):
        compared += 1
        left, right = data.calc(check["left"], metrics), data.calc(check["right"], metrics)
        if left is None or right is None or abs(left - right) > check.get("tolerance", 0.005):
            problems.append(f"check {check['name']!r} failed: {check['left']} = {left}, {check['right']} = {right}")
    return {"compared": compared, "problems": problems}


def _reconcile(name, item, spec, frames, rows) -> list[str]:
    """Groups must add back up to the ungrouped total; a dropped tail is a silent omission."""
    if not item.get("group") or "from" not in item:
        return []
    if item.get("limit") and len(rows) >= item["limit"] and not item.get("other"):
        return []  # a deliberate top-N; render warns through its subtitle instead
    source, problems = _filter(frames[item["from"]], item.get("where")), []
    for column, agg in item.get("agg", {}).items():
        function = agg["fn"] if isinstance(agg, dict) else agg
        if function != "count" and not function.startswith("sum:"):
            continue
        parts, whole = sum(row[column] or 0 for row in rows), _aggregate(source, agg)
        if abs(parts - whole) > max(0.005, abs(whole) * 1e-9):
            problems.append(f"dataset {name}: {column} groups add up to {parts}, the source total is {whole}")
    return problems


def _metric(item, frames, metrics):
    if "calc" in item:
        return data.calc(item["calc"], {k: None if isinstance(v, float) and v != v else v for k, v in metrics.items()})
    if "value" in item:
        return item["value"]
    frame = frames[item["from"]]
    if "agg" in item:
        return _aggregate(_filter(frame, item.get("where")), item["agg"])
    how, field = item["pick"], item["field"]
    if frame.empty:
        return None
    if how in ("first", "last"):
        return frame[field].iloc[0 if how == "first" else -1]
    if how.lstrip("-").isdigit():
        return frame[field].iloc[int(how)]
    if how.startswith(("max:", "min:")):
        name, column = how.split(":", 1)
        group = item_group(frame, column)
        return frame.loc[getattr(group, "idx" + name)(), field]
    column, wanted = how.split("=", 1)
    return frame.loc[frame[column].astype(str) == wanted, field].iloc[0]


def item_group(frame: pd.DataFrame, column: str) -> pd.Series:
    return pd.to_numeric(frame[column])


# ---------------------------------------------------------------- what was actually printed
def audit_pdf(pages: list[str], printed: set[str], used_metrics: dict) -> dict:
    """Every number in the finished PDF must have been produced by the builder, and every metric
    used in the text must have survived into the PDF."""
    problems, total = [], 0
    for number, text in enumerate(pages, start=1):
        for match in re.finditer(r"\d+(?:[.,:]\d+)*", text):
            total += 1
            if match.group() not in printed:
                around = " ".join(text[max(0, match.start() - 40):match.end() + 30].split())
                problems.append(f"page {number}: {match.group()} has no source ({around!r})")
    everything = {token for text in pages for token in tokens(text)}
    for name, shown in used_metrics.items():
        for text in shown:
            missing = [token for token in tokens(text) if token not in everything]
            if missing:
                problems.append(f"metric {name}: {text!r} was written but is not in the PDF")
    return {"numbers": total, "problems": problems}
