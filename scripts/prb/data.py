"""Load source files and answer declarative queries. Nothing here formats or draws."""
from __future__ import annotations

import ast
import csv
import datetime as dt
import hashlib
import json
import operator
import statistics
from pathlib import Path

from . import fmt


class DataError(ValueError):
    pass


# ---------------------------------------------------------------- safe arithmetic
_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
_FUNCTIONS = {"abs": abs, "min": min, "max": max, "round": round}


def calc(expression: str, names: dict):
    """Evaluate + - * / and abs/min/max/round over named values. Missing input or /0 gives None."""
    try:
        tree = ast.parse(expression, mode="eval").body
    except SyntaxError as exc:
        raise DataError(f"Bad calc expression: {expression!r}") from exc
    try:
        return _evaluate(tree, names, expression)
    except (ZeroDivisionError, _Missing):
        return None


class _Missing(Exception):
    pass


def _evaluate(node, names, expression):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in names:
            raise DataError(f"Unknown name {node.id!r} in {expression!r}. Known: {', '.join(sorted(map(str, names)))}")
        if names[node.id] is None:
            raise _Missing
        return names[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        return _BINARY[type(node.op)](_evaluate(node.left, names, expression), _evaluate(node.right, names, expression))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _evaluate(node.operand, names, expression)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS and not node.keywords:
        return _FUNCTIONS[node.func.id](*[_evaluate(arg, names, expression) for arg in node.args])
    raise DataError(f"Only + - * / ( ) abs min max round are allowed in calc: {expression!r}")


# ---------------------------------------------------------------- sources
def read_rows(path: Path, sheet=None) -> list[dict]:
    """Raw rows, untyped. CSV delimiter and encoding are detected; xlsx uses cached values."""
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv", ".txt"):
        return _read_csv(path)
    if suffix == ".json":
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise DataError(f"{path.name}: JSON source must be a list of objects")
        return rows
    if suffix in (".xlsx", ".xlsm"):
        return _read_xlsx(path, sheet)
    raise DataError(f"{path.name}: unsupported type. Use csv, tsv, json or xlsx")


def _read_csv(path: Path) -> list[dict]:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1254"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise DataError(f"{path.name}: encoding is neither UTF-8 nor Windows-1254")
    header = text.split("\n", 1)[0]
    delimiter = max(";\t,|", key=header.count)
    reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
    rows = []
    for number, row in enumerate(reader, start=2):
        if None in row or any(value is None for value in row.values()):
            raise DataError(f"{path.name} line {number}: column count differs from the header")
        rows.append({key.strip(): value.strip() for key, value in row.items()})
    return rows


def _read_xlsx(path: Path, sheet) -> list[dict]:
    try:
        import openpyxl
    except ImportError as exc:
        raise DataError("Reading xlsx needs openpyxl: python -m pip install openpyxl") from exc
    book = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        if sheet and sheet not in book.sheetnames:
            raise DataError(f"{path.name}: no sheet {sheet!r}. Sheets: {', '.join(book.sheetnames)}")
        table = [list(row) for row in (book[sheet] if sheet else book.worksheets[0]).iter_rows(values_only=True)]
    finally:
        book.close()
    table = [row for row in table if any(cell not in (None, "") for cell in row)]
    if not table:
        raise DataError(f"{path.name}: sheet is empty")
    header = [str(cell).strip() if cell is not None else "" for cell in table[0]]
    used = [index for index, name in enumerate(header) if name]
    return [{header[i]: (row[i] if i < len(row) else None) for i in used} for row in table[1:]]


def load_source(name: str, spec: dict, base: Path) -> dict:
    path = (base / spec["file"]).resolve()
    if not path.is_file():
        raise DataError(f"Source {name!r}: file not found: {path}")
    raw = read_rows(path, spec.get("sheet"))
    if not raw:
        raise DataError(f"Source {name!r}: {path.name} has no rows")
    columns = list(raw[0])
    types = spec.get("types", {})
    unknown = set(types) - set(columns)
    if unknown:
        raise DataError(f"Source {name!r}: types name missing columns {sorted(unknown)}. Columns: {columns}")
    locale = spec.get("number_locale", "auto")
    rows = [_convert_row(name, row, line, types, locale) for line, row in enumerate(raw, start=2)]
    for field, expression in spec.get("derive", {}).items():
        rows = [{**row, field: calc(expression, row)} for row in rows]
    return {"name": name, "path": path, "rows": rows, "label": spec.get("label", path.name),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "columns": list(rows[0])}


def _convert_row(source, row, line, types, locale) -> dict:
    converted = {}
    for field, value in row.items():
        kind = types.get(field, "text")
        try:
            if kind == "number":
                converted[field] = fmt.parse_number(value, locale)
            elif kind == "date":
                converted[field] = fmt.parse_date(value)
            elif kind == "text":
                converted[field] = "" if value is None else str(value).strip()
            else:
                raise DataError(f"Source {source!r}: type of {field!r} must be number, date or text")
        except fmt.FormatError as exc:
            raise DataError(f"Source {source!r} row {line}, column {field!r}: {exc}") from exc
    return converted


# ---------------------------------------------------------------- queries
def _comparable(sample, target):
    return fmt.parse_date(target) if isinstance(sample, dt.date) and isinstance(target, str) else target


def matches(row: dict, condition: list) -> bool:
    field, op, *rest = condition
    if field not in row:
        raise DataError(f"where: unknown column {field!r}. Columns: {', '.join(map(str, row))}")
    value = row[field]
    if op == "empty":
        return value in (None, "")
    if op == "notempty":
        return value not in (None, "")
    if not rest:
        raise DataError(f"where: {condition} needs a value")
    target = rest[0]
    if op == "in":
        return value in [_comparable(value, item) for item in target]
    if op == "contains":
        return str(target).casefold() in str(value or "").casefold()
    if op == "=":
        return value == _comparable(value, target)
    if op == "!=":
        return value != _comparable(value, target)
    if value in (None, ""):
        return False
    if op == "between":
        low, high = (_comparable(value, item) for item in target)
        return low <= value <= high
    ordered = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}
    if op not in ordered:
        raise DataError(f"where: unknown operator {op!r}")
    return ordered[op](value, _comparable(value, target))


def filter_rows(rows, where) -> list[dict]:
    return [row for row in rows if all(matches(row, condition) for condition in where or [])]


def aggregate(rows: list[dict], agg) -> float | int | None:
    """agg: 'count' | 'sum:col' | 'avg:col' | 'min:col' | 'max:col' | 'median:col' | 'distinct:col'
    or {'fn': <that>, 'where': [...]} for a conditional aggregate."""
    if isinstance(agg, dict):
        return aggregate(filter_rows(rows, agg.get("where")), agg["fn"])
    if agg == "count":
        return len(rows)
    name, _, field = agg.partition(":")
    if rows and field not in rows[0]:
        raise DataError(f"agg {agg!r}: unknown column. Columns: {', '.join(map(str, rows[0]))}")
    values = [row[field] for row in rows if row[field] not in (None, "")]
    if name == "distinct":
        return len(set(values))
    if name not in ("sum", "avg", "min", "max", "median"):
        raise DataError(f"Unknown aggregate {agg!r}")
    if any(isinstance(value, str) for value in values):
        raise DataError(f"agg {agg!r}: column is text. Declare it as number in the source types")
    if name == "sum":
        total = sum(fmt.Decimal(str(value)) for value in values)
        return int(total) if total == int(total) else float(total)
    if not values:
        return None
    if name == "avg":
        return float(sum(fmt.Decimal(str(value)) for value in values) / len(values))
    return {"min": min, "max": max, "median": statistics.median}[name](values)


def group_key(row: dict, key: str):
    """'col' or 'day:|week:|month:|quarter:|year:|weekday:' + date column."""
    part, _, field = key.rpartition(":")
    if field not in row:
        raise DataError(f"group: unknown column {field!r}. Columns: {', '.join(map(str, row))}")
    value = row[field]
    if not part or value is None:
        return value
    if not isinstance(value, dt.date):
        raise DataError(f"group {key!r}: {field!r} is not a date column")
    if part == "day":
        return value.isoformat()
    if part == "week":
        return (value - dt.timedelta(days=value.weekday())).isoformat()
    if part == "month":
        return f"{value:%Y-%m}"
    if part == "quarter":
        return f"{value.year}-Q{(value.month - 1) // 3 + 1}"
    if part == "year":
        return str(value.year)
    if part == "weekday":
        return value.weekday()
    raise DataError(f"group: unknown date part {part!r}")


def group_name(key: str) -> str:
    """Output column of a group key: 'month:tarih' -> 'month'."""
    part, _, field = key.rpartition(":")
    return part or field


def query(rows: list[dict], spec: dict) -> list[dict]:
    """Filter, group, aggregate, calc, sort, limit. Rows beyond `limit` fold into `other`."""
    selected = filter_rows(rows, spec.get("where"))
    keys = spec.get("group")
    if not keys:
        result = [dict(row) for row in selected]
    else:
        keys = [keys] if isinstance(keys, str) else keys
        buckets: dict[tuple, list] = {}
        for row in selected:
            buckets.setdefault(tuple(group_key(row, key) for key in keys), []).append(row)
        result = _aggregate_buckets(buckets, keys, spec)
    return _sort_and_limit(result, spec)


def _aggregate_buckets(buckets, keys, spec) -> list[dict]:
    names = [group_name(key) for key in keys]
    ranked = [{**dict(zip(names, bucket)), "_rows": rows} for bucket, rows in buckets.items()]
    return [_summarise(row, spec) for row in ranked]


def _summarise(row, spec) -> dict:
    summary = {**row, **{name: aggregate(row["_rows"], agg) for name, agg in spec.get("agg", {}).items()}}
    for name, expression in spec.get("calc", {}).items():
        summary[name] = calc(expression, {k: v for k, v in summary.items() if k != "_rows"})
    return summary


def _sort_and_limit(result, spec) -> list[dict]:
    order = spec.get("sort")
    if order:
        field = order.lstrip("-")
        if result and field not in result[0]:
            raise DataError(f"sort: unknown column {field!r}")
        filled = sorted((r for r in result if r[field] is not None), key=lambda r: r[field], reverse=order.startswith("-"))
        result = filled + [r for r in result if r[field] is None]
    limit = spec.get("limit")
    if limit and len(result) > limit:
        rest, result = result[limit:], result[:limit]
        if spec.get("other"):
            result = result + [_fold(rest, spec)]
    return [{key: value for key, value in row.items() if key != "_rows"} for row in result]


def _fold(rest, spec) -> dict:
    """Aggregate the tail from its raw rows, so averages and ratios in 'other' stay correct."""
    if not spec.get("group"):
        raise DataError("other: only works with group")
    keys = [spec["group"]] if isinstance(spec["group"], str) else spec["group"]
    rows = [row for item in rest for row in item["_rows"]]
    head = {group_name(key): None for key in keys}
    head[group_name(keys[0])] = spec["other"]
    return _summarise({**head, "_rows": rows, "_other": True}, spec)


# ---------------------------------------------------------------- report-level resolution
def pick(rows: list[dict], how: str, field: str):
    """first | last | max:col | min:col | <n> | key=value"""
    if not rows:
        return None
    if how in ("first", "last"):
        row = rows[0 if how == "first" else -1]
    elif how.lstrip("-").isdigit():
        row = rows[int(how)]
    elif ":" in how and how.split(":")[0] in ("max", "min"):
        name, column = how.split(":", 1)
        candidates = [r for r in rows if r[column] is not None and not r.get("_other")]
        row = (max if name == "max" else min)(candidates, key=lambda r: r[column])
    elif "=" in how:
        column, wanted = how.split("=", 1)
        found = [r for r in rows if str(r[column]) == wanted]
        if len(found) != 1:
            raise DataError(f"pick {how!r}: {len(found)} rows match, expected 1")
        row = found[0]
    else:
        raise DataError(f"Unknown pick {how!r}")
    if field not in row:
        raise DataError(f"pick: unknown field {field!r}. Fields: {', '.join(row)}")
    return row[field]


def resolve(spec: dict, base: Path) -> dict:
    """Load sources and compute every dataset and metric declared in the report spec."""
    sources = {name: load_source(name, item, base) for name, item in spec.get("sources", {}).items()}

    def rows_of(name, owner):
        if name in sources:
            return sources[name]["rows"]
        if name in datasets:
            return datasets[name]
        raise DataError(f"{owner}: unknown source {name!r}. Known: {', '.join([*sources, *datasets])}")

    datasets: dict[str, list] = {}
    for name, item in spec.get("datasets", {}).items():
        datasets[name] = [dict(r) for r in item["rows"]] if "rows" in item else query(rows_of(item["from"], f"dataset {name}"), item)
    metrics: dict[str, object] = {}
    for name, item in spec.get("metrics", {}).items():
        if "calc" in item:
            metrics[name] = calc(item["calc"], metrics)
        elif "pick" in item:
            metrics[name] = pick(rows_of(item["from"], f"metric {name}"), item["pick"], item["field"])
        elif "agg" in item:
            metrics[name] = aggregate(filter_rows(rows_of(item["from"], f"metric {name}"), item.get("where")), item["agg"])
        elif "value" in item:
            if not item.get("why"):
                raise DataError(f"metric {name}: a typed-in value needs 'why' (target, assumption, external source)")
            metrics[name] = item["value"]
        else:
            raise DataError(f"metric {name}: needs calc, pick, agg or value")
    return {"sources": sources, "datasets": datasets, "metrics": metrics}


def profile(path: Path, sheet=None) -> dict:
    """What a careful analyst checks first: types, gaps, duplicates, ranges, odd values."""
    raw = read_rows(path, sheet)
    columns = {}
    for field in raw[0] if raw else []:
        values = [row.get(field) for row in raw]
        filled = [value for value in values if value not in (None, "")]
        kind, parsed, note = _guess(filled)
        info = {"type": kind, "empty": len(values) - len(filled), "distinct": len(set(map(str, filled)))}
        if note:
            info["note"] = note
        if parsed:
            info.update(min=str(min(parsed)), max=str(max(parsed)))
            if kind == "number":
                info.update(sum=round(sum(parsed), 2), negative=sum(v < 0 for v in parsed), zero=sum(v == 0 for v in parsed))
        elif info["distinct"] <= 12:
            info["values"] = sorted(set(map(str, filled)))
        columns[field] = info
    seen = [json.dumps(row, default=str, sort_keys=True) for row in raw]
    return {"file": str(path), "rows": len(raw), "duplicate_rows": len(seen) - len(set(seen)), "columns": columns}


def _guess(filled):
    if not filled:
        return "text", [], "always empty"
    try:
        return "date", [fmt.parse_date(value) for value in filled], None
    except (fmt.FormatError, ValueError):
        pass
    failure = None
    for locale in ("auto", "tr", "en"):
        try:
            parsed = [fmt.parse_number(value, locale) for value in filled]
            if any(isinstance(v, str) and v.isdigit() and (len(v) > 9 or v.startswith("0") and len(v) > 1) for v in filled):
                return "text", [], "looks like an identifier; keep as text"
            if locale != "auto":
                return "number", parsed, "ambiguous separators: set number_locale explicitly"
            return "number", parsed, None
        except fmt.FormatError as exc:
            failure = str(exc)
            if "Ambiguous" not in failure:
                break
    return "text", [], None
