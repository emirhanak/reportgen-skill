"""Locale-aware number, currency and date formatting plus tolerant parsing (tr / en)."""
from __future__ import annotations

import datetime as dt
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

NBSP = "\u00a0"
MINUS = "\u2212"

MONTHS = {
    "tr": ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
}
MONTHS_SHORT = {
    "tr": ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}
WEEKDAYS = {
    "tr": ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}
SCALES = {
    "tr": [(1_000_000_000, "mr"), (1_000_000, "mn"), (1_000, "bin")],
    "en": [(1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")],
}
CURRENCY = {
    "TRY": {"tr": "{n}" + NBSP + "TL", "en": "TRY" + NBSP + "{n}"},
    "USD": {"tr": "{n}" + NBSP + "$", "en": "${n}"},
    "EUR": {"tr": "{n}" + NBSP + "€", "en": "€{n}"},
    "GBP": {"tr": "{n}" + NBSP + "£", "en": "£{n}"},
}
FORMAT_HELP = (
    "int, num0-num4, pct0-pct2 (0.12 -> %12), pp1 (points), money0-money2, "
    "moneyc (compact), compact, x1/x2 (multiplier), date, datelong, month, monthlong, text; "
    "prefix + for a signed value, e.g. +pct1"
)


class FormatError(ValueError):
    pass


def _round(value, digits: int) -> Decimal:
    # str() first: rounds the number people see (2.675 -> 2.68), not its binary neighbour.
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)


def group_number(value, digits: int, locale: str) -> str:
    """Absolute value with thousands separators; the caller adds the sign."""
    text = f"{abs(_round(value, digits)):,.{digits}f}"
    if locale == "tr":
        text = text.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return text


def as_date(value) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}", text):
        text += "-01"
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError as exc:
        raise FormatError(f"Not a date: {value!r}") from exc


def format_value(value, spec: str, locale: str = "tr", currency: str = "TRY") -> str:
    """Format one value. None becomes an en dash, so a missing number never reads as zero."""
    if value is None or value == "":
        return "–"
    if spec == "text":
        return str(value)
    if spec in ("date", "datelong", "month", "monthlong"):
        return _format_date(value, spec, locale)
    signed = spec.startswith("+")
    match = re.fullmatch(r"(int|num|pct|pp|money|moneyc|compact|x)(\d?)", spec.lstrip("+"))
    if not match:
        raise FormatError(f"Unknown format {spec!r}. Use: {FORMAT_HELP}")
    kind, digits = match.group(1), int(match.group(2) or 0)
    if isinstance(value, str):
        raise FormatError(f"Format {spec!r} needs a number, got text {value!r}")
    body, is_zero = _format_body(kind, value, digits, locale, currency)
    if is_zero:
        return body
    return (MINUS if value < 0 else "+" if signed else "") + body


def _format_date(value, spec: str, locale: str) -> str:
    day = as_date(value)
    if spec == "date":
        return day.strftime("%d.%m.%Y") if locale == "tr" else f"{day.day} {MONTHS_SHORT['en'][day.month - 1]} {day.year}"
    if spec == "datelong":
        return f"{day.day}{NBSP}{MONTHS[locale][day.month - 1]}{NBSP}{day.year}"
    if spec == "monthlong":
        return f"{MONTHS[locale][day.month - 1]} {day.year}"
    return f"{MONTHS_SHORT[locale][day.month - 1]} {day.year % 100:02d}"


def _format_body(kind, value, digits, locale, currency) -> tuple[str, bool]:
    if kind == "pct":
        text = group_number(value * 100, digits, locale)
        return (f"%{text}" if locale == "tr" else f"{text}%"), _round(value * 100, digits) == 0
    if kind == "pp":
        unit = "puan" if locale == "tr" else "pp"
        return f"{group_number(value * 100, digits, locale)}{NBSP}{unit}", _round(value * 100, digits) == 0
    if kind in ("compact", "moneyc"):
        text = _compact(value, locale)
        if kind == "moneyc":
            text = _with_currency(text, locale, currency)
        return text, value == 0
    digits = 0 if kind == "int" else digits
    text = group_number(value, digits, locale)
    is_zero = _round(value, digits) == 0
    if kind == "money":
        return _with_currency(text, locale, currency), is_zero
    if kind == "x":
        return f"{text}x", is_zero
    return text, is_zero


def _with_currency(text: str, locale: str, currency: str) -> str:
    pattern = CURRENCY.get(currency, {}).get(locale)
    return pattern.format(n=text) if pattern else f"{text}{NBSP}{currency}"


def _compact(value, locale: str) -> str:
    size = abs(value)
    for index, (limit, unit) in enumerate(SCALES[locale]):
        if size < limit or size < 10_000:  # under ten thousand the full number is shorter to read
            continue
        digits = 0 if size / limit >= 100 else 1
        scaled = _round(size / limit, digits)
        if scaled >= 1000 and index > 0:  # 999,950 must read 1.0M, not 1,000K
            limit, unit = SCALES[locale][index - 1]
            scaled, digits = _round(size / limit, 1), 1
        text = group_number(scaled, digits, locale)
        text = re.sub(r"[.,]0$", "", text)
        return f"{text}{NBSP}{unit}" if locale == "tr" else f"{text}{unit}"
    return group_number(size, 0 if float(size).is_integer() else 1, locale)


def parse_number(raw, locale: str = "auto"):
    """Parse '1.234,56', '1,234.56', '%12,5', '₺1.200', '(45)'. Returns None for blanks.

    With locale='auto' an ambiguous value such as '1.234' raises, because guessing
    would silently change the number a thousandfold.
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return None if raw != raw else raw
    text = str(raw).replace(NBSP, " ").replace("\u202f", " ").replace(MINUS, "-").strip()
    if text in ("", "-", "–", "—", "null", "NULL", "NaN", "nan", "None"):
        return None
    negative = text.startswith("(") and text.endswith(")")
    percent = "%" in text
    text = re.sub(r"(?i)\s|TL|TRY|USD|EUR|GBP|[₺$€£%()]", "", text)
    if not re.fullmatch(r"[+-]?\d[\d.,]*", text):
        raise FormatError(f"Not a number: {raw!r}")
    text = _normalise_separators(text, locale, raw)
    try:
        number = Decimal(text)
    except InvalidOperation as exc:
        raise FormatError(f"Not a number: {raw!r}") from exc
    if percent:
        number /= 100
    if negative:
        number = -number
    return int(number) if number == number.to_integral_value() and "." not in text and not percent else float(number)


def _normalise_separators(text: str, locale: str, raw) -> str:
    if locale == "tr":
        return text.replace(".", "").replace(",", ".")
    if locale == "en":
        return text.replace(",", "")
    has_dot, has_comma = "." in text, "," in text
    if has_dot and has_comma:
        return text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    separator = "." if has_dot else "," if has_comma else None
    if separator is None:
        return text
    if text.count(separator) > 1:
        return text.replace(separator, "")
    if len(text.split(separator)[1]) == 3:
        raise FormatError(f"Ambiguous number {raw!r}: set number_locale to 'tr' or 'en' for this source")
    return text.replace(",", ".")


def parse_date(raw):
    if raw is None or raw == "":
        return None
    if isinstance(raw, dt.datetime):
        return raw.date()
    if isinstance(raw, dt.date):
        return raw
    text = str(raw).strip()
    match = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if match:
        return dt.date(*map(int, match.groups()))
    match = re.match(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", text)
    if match:
        day, month, year = map(int, match.groups())
        return dt.date(year, month, day)
    raise FormatError(f"Not a date: {raw!r} (use YYYY-MM-DD or DD.MM.YYYY)")
