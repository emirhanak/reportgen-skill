"""Shared state of one build: resolved data, formatting, and the register of every printed number."""
from __future__ import annotations

import re
from html import escape

from . import fmt

WORDS = {
    "tr": {"target": "Hedef", "source": "Kaynak", "how_to_read": "Nasıl okunur", "chart": "Grafik", "table": "Tablo",
           "contents": "İçindekiler", "findings": "Öne çıkanlar", "decision": "Beklenen karar", "owner": "Sorumlu",
           "due": "Süre", "impact": "Beklenen etki", "measure": "Ölçüt", "high": "Önce bu", "medium": "Sonra",
           "low": "Fırsat olunca", "total": "Toplam", "method": "Veri ve yöntem", "file": "Dosya", "rows": "Satır",
           "period": "Dönem", "used_for": "Kaynak adı", "definitions": "Göstergeler nasıl hesaplandı",
           "assumptions": "Veriden gelmeyen, elle girilen değerler", "good": "iyi", "warn": "dikkat", "bad": "sorunlu",
           "and_above": "ve üzeri", "and_below": "ve altı", "prepared": "Hazırlayan", "date": "Tarih",
           "method_note": "Rapordaki sayılar bu dosyalardan hesaplandı ve ikinci bir yöntemle yeniden hesaplanarak karşılaştırıldı."},
    "en": {"target": "Target", "source": "Source", "how_to_read": "How to read", "chart": "Chart", "table": "Table",
           "contents": "Contents", "findings": "Key findings", "decision": "Decision needed", "owner": "Owner",
           "due": "Due", "impact": "Expected effect", "measure": "Measured by", "high": "Do first", "medium": "Next",
           "low": "When possible", "total": "Total", "method": "Data and method", "file": "File", "rows": "Rows",
           "period": "Period", "used_for": "Source", "definitions": "How the measures are calculated",
           "assumptions": "Values entered by hand, not from the data", "good": "good", "warn": "watch", "bad": "problem",
           "and_above": "and above", "and_below": "and below", "prepared": "Prepared by", "date": "Date",
           "method_note": "Every figure in this report was calculated from these files, then recalculated with a second method and compared."},
}
# A number token: digits with inner separators. Letters may touch it (Q4, 5'i, 12x).
NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")


class SpecError(ValueError):
    pass


class Num(str):
    """Text produced from data; the canvas registers it when it is actually drawn."""


def tokens(text: str) -> list[str]:
    return NUMBER.findall(str(text))


class Context:
    def __init__(self, spec: dict, resolved: dict, theme: dict):
        meta = spec.get("meta", {})
        self.spec, self.theme = spec, theme
        self.locale, self.currency = meta.get("locale", "tr"), meta.get("currency", "TRY")
        if self.locale not in WORDS:
            raise SpecError(f"meta.locale must be one of {', '.join(WORDS)}")
        self.sources, self.datasets, self.metrics = resolved["sources"], resolved["datasets"], resolved["metrics"]
        self.printed: set[str] = set()
        self.used_metrics: dict[str, set] = {}
        self.assumptions: list[tuple[str, str]] = []
        self.warnings: list[str] = []
        self.counters = {"chart": 0, "table": 0}
        self.pages: dict[str, int] = {}

    # -- lookups
    def t(self, key: str) -> str:
        return self.spec.get("words", {}).get(key) or WORDS[self.locale][key]

    def rows(self, name: str) -> list[dict]:
        if name in self.datasets:
            return self.datasets[name]
        if name in self.sources:
            return self.sources[name]["rows"]
        raise SpecError(f"Unknown dataset {name!r}. Known: {', '.join([*self.datasets, *self.sources])}")

    def metric(self, name: str):
        if name not in self.metrics:
            raise SpecError(f"Unknown metric {name!r}. Known: {', '.join(self.metrics)}")
        return self.metrics[name]

    def metric_format(self, name: str) -> str:
        return self.spec["metrics"][name].get("format", "text" if isinstance(self.metrics[name], str) else "int")

    # -- formatting and registration
    def number(self, value, form: str) -> Num:
        return Num(fmt.format_value(value, form, self.locale, self.currency))

    def keep(self, text) -> str:
        if isinstance(text, Num):
            self.printed.update(tokens(text))
        return str(text)

    def put(self, value, form: str) -> str:
        return self.keep(self.number(value, form))

    def label(self, value, form: str | None = None) -> str:
        """A category name from the data. Digits inside it (a size, a product code) are data too."""
        if form == "weekday":
            return fmt.WEEKDAYS[self.locale][int(value)]
        text = "–" if value in (None, "") else str(value)
        if form and not (form.startswith(("month", "date")) and not re.match(r"\d{4}-\d{2}", text)):
            text = fmt.format_value(value, form, self.locale, self.currency)
        return self.keep(Num(text))

    def put_metric(self, name: str, form: str | None = None) -> str:
        value, form = self.metric(name), form or self.metric_format(name)
        text = self.put(value, form)
        self.used_metrics.setdefault(name, set()).add(text)
        return text

    def declared(self, text: str) -> str:
        """Report identity (title, period, names) is typed by the author and trusted as such."""
        return self.keep(Num(text))

    # -- prose
    def prose(self, text: str, where: str) -> str:
        """Escape prose, fill {{metric|format}} and [[typed value|reason]], and refuse loose digits."""
        out, position = [], 0
        for match in re.finditer(r"\{\{\s*([^}|]+?)\s*(?:\|\s*([^}]+?)\s*)?\}\}|\[\[(.+?)\|(.+?)\]\]", text):
            out.append(self._plain(text[position:match.start()], where))
            if match.group(1):
                out.append(f'<span class="n">{escape(self.put_metric(match.group(1), match.group(2)))}</span>')
            else:
                shown, reason = match.group(3).strip(), match.group(4).strip()
                if (shown, reason) not in self.assumptions:
                    self.assumptions.append((shown, reason))
                self.keep(Num(shown + " " + reason))
                out.append(escape(shown))
            position = match.end()
        out.append(self._plain(text[position:], where))
        html = "".join(out)
        html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
        return re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<em>\1</em>", html)

    def _plain(self, text: str, where: str) -> str:
        if "{{" in text or "[[" in text:
            raise SpecError(f"{where}: broken placeholder in {text!r}. Use {{{{metric}}}} or [[value|reason]]")
        loose = tokens(text)
        if loose:
            raise SpecError(f"{where}: number {', '.join(loose)} is typed by hand in {text.strip()[:90]!r}. "
                            "Bind it as {{metric}}, or declare it as [[value|why it is not in the data]]")
        return escape(text)

    def warn(self, message: str):
        if message not in self.warnings:
            self.warnings.append(message)
