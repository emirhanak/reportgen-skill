"""Run: python tests/test_report.py   (browser tests take a few seconds)"""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from prb import charts, data, fmt, theme, verify  # noqa: E402
from prb.context import Context, SpecError  # noqa: E402

N = fmt.NBSP


class Formatting(unittest.TestCase):
    def test_turkish(self):
        cases = [(1234567.891, "money2", f"1.234.567,89{N}TL"), (0.1234, "pct1", "%12,3"), (-0.034, "+pp1", f"−3,4{N}puan"),
                 (0.05, "+pct1", "+%5,0"), (128537, "moneyc", f"129{N}bin{N}TL"), (2653445, "moneyc", f"2,7{N}mn{N}TL"),
                 (1284, "moneyc", f"1.284{N}TL"), ("2026-08-05", "datelong", f"5{N}Ağustos{N}2026"), (2.675, "num2", "2,68"),
                 (0, "+int", "0"), (-0.0001, "pct1", "%0,0"), (None, "int", "–")]
        for value, form, expected in cases:
            with self.subTest(form=form, value=value):
                self.assertEqual(fmt.format_value(value, form), expected)

    def test_english(self):
        self.assertEqual(fmt.format_value(1234567.891, "money2", "en", "USD"), "$1,234,567.89")
        self.assertEqual(fmt.format_value(0.1234, "pct1", "en"), "12.3%")

    def test_rounding_up_to_next_scale(self):
        self.assertEqual(fmt.format_value(999_960, "compact"), f"1{N}mn")

    def test_parse(self):
        for raw, expected in [("1.234,56", 1234.56), ("1,234.56", 1234.56), ("%12,5", 0.125), ("(45)", -45), ("₺1.200,00", 1200), ("−3", -3), ("", None)]:
            with self.subTest(raw=raw):
                self.assertEqual(fmt.parse_number(raw), expected)
        self.assertEqual(fmt.parse_number("1.234", "tr"), 1234)

    def test_ambiguous_number_is_refused(self):
        with self.assertRaises(fmt.FormatError):
            fmt.parse_number("1.234")


class Queries(unittest.TestCase):
    rows = [{"g": "a", "v": 10, "w": 1}, {"g": "a", "v": 30, "w": 3}, {"g": "b", "v": 5, "w": 1}, {"g": "c", "v": 1, "w": 9}]

    def test_other_row_recalculates_ratio_from_raw_rows(self):
        out = data.query(self.rows, {"group": "g", "agg": {"v": "sum:v", "w": "sum:w"}, "calc": {"r": "v / w"}, "sort": "-v", "limit": 1, "other": "Diğer"})
        self.assertEqual([r["g"] for r in out], ["a", "Diğer"])
        self.assertAlmostEqual(out[1]["r"], 6 / 10)

    def test_calc_is_not_eval(self):
        for text in ("__import__('os')", "a.b", "open('x')", "a if a else 1", "'x' * 9"):
            with self.subTest(text=text), self.assertRaises(data.DataError):
                data.calc(text, {"a": 1})
        self.assertIsNone(data.calc("a / b", {"a": 1, "b": 0}))

    def test_unknown_column_is_named(self):
        with self.assertRaisesRegex(data.DataError, "yok"):
            data.query(self.rows, {"where": [["yok", "=", 1]]})


class Themes(unittest.TestCase):
    def test_presets_pass_their_own_checks(self):
        for preset in (ROOT / "themes").glob("*.json"):
            with self.subTest(preset=preset.stem):
                loaded = theme.load_theme(preset.stem, ROOT)
                self.assertGreaterEqual(theme.contrast(loaded["muted"], "#FFFFFF"), 4.5)

    def test_pale_brand_is_darkened_for_text(self):
        loaded = theme.load_theme({"brand": "#FFD400"}, ROOT)
        self.assertGreaterEqual(theme.contrast(loaded["brand_ink"], "#FFFFFF"), 4.5)
        self.assertEqual(loaded["on_brand"], "#14191D")

    def test_colour_blind_clash_is_refused(self):
        with self.assertRaisesRegex(theme.ThemeError, "colour blindness|alike"):
            theme.load_theme({"categorical": ["#A83A6B", "#1E8A7A"][::-1] + ["#A83A6B"]}, ROOT)


def spec_with(rows="ay,tutar\n2026-01-05,100\n2026-02-05,250\n2026-03-05,175\n", **changes):
    folder = Path(tempfile.mkdtemp(prefix="prb-test-"))
    (folder / "d.csv").write_text(rows, encoding="utf-8")
    spec = {"meta": {"title": "Deneme raporu", "org": "Test A.Ş.", "date": "2026-12-27", "file": "t"}, "cover": False,
            "sources": {"s": {"file": "d.csv", "label": "Deneme", "number_locale": "en", "types": {"ay": "date", "tutar": "number"}}},
            "datasets": {"m": {"from": "s", "group": "month:ay", "agg": {"t": "sum:tutar"}, "sort": "month"}},
            "metrics": {"top": {"from": "s", "agg": "sum:tutar", "format": "money0", "label": "Toplam"}},
            "blocks": [{"type": "text", "text": "Toplam {{top}} oldu."}, {"type": "method"}]}
    spec.update(changes)
    return folder, spec


def context_for(spec, folder):
    return Context(spec, data.resolve(spec, folder), theme.load_theme("petrol", folder))


class Honesty(unittest.TestCase):
    def setUp(self):
        self.folder, self.spec = spec_with()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_typed_number_in_prose_is_refused(self):
        with self.assertRaisesRegex(SpecError, "typed by hand"):
            context_for(self.spec, self.folder).prose("Satış 525 TL oldu", "text")

    def test_declared_number_is_listed(self):
        context = context_for(self.spec, self.folder)
        self.assertEqual(context.prose("[[30 gün|yasal süre]] içinde", "text"), "30 gün içinde")
        self.assertEqual(context.assumptions, [("30 gün", "yasal süre")])

    def test_prose_is_escaped(self):
        self.assertNotIn("<script", context_for(self.spec, self.folder).prose("<script>x</script>", "text"))

    def test_second_method_agrees_then_catches_a_wrong_value(self):
        resolved = data.resolve(self.spec, self.folder)
        self.assertEqual(verify.recalculate(self.spec, self.folder, resolved)["problems"], [])
        wrong = copy.deepcopy(resolved)
        wrong["metrics"]["top"] = 526
        wrong["datasets"]["m"][1]["t"] = 251
        problems = " ".join(verify.recalculate(self.spec, self.folder, wrong)["problems"])
        self.assertIn("metric top", problems)
        self.assertIn("dataset m row 2", problems)
        self.assertIn("add up to", problems)

    def test_first_and_last_date_are_recalculated(self):
        self.spec["metrics"]["start"] = {"from": "s", "agg": "min:ay", "format": "datelong"}
        resolved = data.resolve(self.spec, self.folder)
        self.assertEqual(verify.recalculate(self.spec, self.folder, resolved)["problems"], [])
        resolved["metrics"]["start"] = resolved["metrics"]["start"].replace(day=6)
        self.assertIn("metric start", " ".join(verify.recalculate(self.spec, self.folder, resolved)["problems"]))

    def test_failed_reconciliation(self):
        self.spec["checks"] = [{"name": "eşit", "left": "top", "right": "top + 1"}]
        self.assertIn("eşit", " ".join(verify.recalculate(self.spec, self.folder, data.resolve(self.spec, self.folder))["problems"]))

    def test_changed_number_in_pdf_text_is_caught(self):
        self.assertEqual(verify.audit_pdf(["Toplam 525 TL"], {"525"}, {"top": {"525 TL"}})["problems"], [])
        self.assertEqual(len(verify.audit_pdf(["Toplam 535 TL"], {"525"}, {"top": {"525 TL"}})["problems"]), 2)

    def test_waterfall_must_close(self):
        self.spec["metrics"]["half"] = {"calc": "top / 2"}
        steps = [{"label": "Satış", "metric": "top"}, {"label": "Gider", "metric": "half", "kind": "subtract"}, {"label": "Kalan", "metric": "top"}]
        with self.assertRaisesRegex(charts.ChartError, "step is missing"):
            charts.draw(context_for(self.spec, self.folder), {"kind": "waterfall", "title": "x", "steps": steps}, 493)

    def test_ratio_total_cannot_be_summed(self):
        from prb import render
        self.spec["datasets"]["m"]["calc"] = {"o": "t / 1000"}
        block = {"type": "table", "title": "x", "data": "m", "columns": [{"field": "month", "label": "Ay"}, {"field": "o", "label": "Oran", "format": "pct1"}], "total": {"o": "sum"}}
        with self.assertRaisesRegex(SpecError, "ratio"):
            render.render_table(context_for(self.spec, self.folder), block, 493)


class EveryChart(unittest.TestCase):
    """Awkward shapes: one row, negatives, zeros, long Turkish names, many periods."""

    def draw(self, rows, block, width=493):
        folder, spec = spec_with()
        self.addCleanup(shutil.rmtree, folder, True)
        spec["datasets"] = {"x": {"rows": rows}}
        spec["metrics"]["mid"] = {"value": 5, "why": "sınır"}
        return charts.draw(context_for(spec, folder), {"title": "t", "data": "x", **block}, width)

    def test_bars_with_negative_and_long_names(self):
        rows = [{"a": "Kapüşonlu fermuarlı sweatshirt ve hırka", "v": 120}, {"a": "Iğdır şubesi", "v": -45}, {"a": "Çok küçük", "v": 0}]
        for width in (493, 233):
            self.assertIn("−45", self.draw(rows, {"kind": "bars", "label": "a", "value": "v"}, width))

    def test_single_bar_and_all_zero(self):
        self.draw([{"a": "Tek", "v": 1}], {"kind": "bars", "label": "a", "value": "v"})
        self.draw([{"a": "x", "v": 0}, {"a": "y", "v": 0}], {"kind": "columns", "label": "a", "value": "v"})

    def test_many_columns_fall_back_to_axis(self):
        svg = self.draw([{"a": f"2026-01-{d:02d}", "v": 1000 + d} for d in range(1, 32)], {"kind": "columns", "label": "a", "label_format": "date", "value": "v"})
        self.assertNotIn("1.031", svg)

    def test_converging_lines_keep_labels_apart(self):
        rows = [{"a": str(i), "p": 10 + i, "q": 10.1 + i, "r": 10.2 + i} for i in range(6)]
        self.draw(rows, {"kind": "lines", "label": "a", "format": "num1", "series": [{"field": f, "name": f.upper()} for f in "pqr"]})

    def test_stack_refuses_negative(self):
        with self.assertRaises(charts.ChartError):
            self.draw([{"a": "x", "p": 1, "q": -1}], {"kind": "stack", "label": "a", "series": [{"field": "p", "name": "P"}, {"field": "q", "name": "Q"}]})


class EndToEnd(unittest.TestCase):
    def build(self, folder, spec):
        (folder / "r.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "report.py"), "build", str(folder / "r.json")], capture_output=True, encoding="utf-8", timeout=120)

    def test_minimal_report_and_turkish_text_survive(self):
        import pymupdf
        folder, spec = spec_with(blocks=[{"type": "text", "title": "Iğdır, İzmir, ÇĞİÖŞÜ çğıöşü ₺", "text": "Toplam {{top}} oldu."}, {"type": "method"}])
        self.addCleanup(shutil.rmtree, folder, True)
        result = self.build(folder, spec)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with pymupdf.open(folder / "t.pdf") as document:
            text = document[0].get_text().replace(N, " ")
            self.assertAlmostEqual(document[0].rect.width, 595.28, delta=1)
        self.assertIn("Iğdır, İzmir, ÇĞİÖŞÜ çğıöşü ₺", text)
        self.assertIn("525 TL", text)

    def test_long_table_flows_over_pages_and_overwide_text_is_caught(self):
        rows = "ay,tutar\n" + "".join(f"2026-01-{d % 28 + 1:02d},{d}.5\n" for d in range(90))
        table = {"type": "table", "title": "Uzun liste", "subtitle": "Tümü", "data": "s", "columns": [{"field": "ay", "label": "Gün", "format": "date"}, {"field": "tutar", "label": "Tutar", "format": "money2"}]}
        folder, spec = spec_with(rows, blocks=[table, {"type": "method"}])
        self.addCleanup(shutil.rmtree, folder, True)
        result = self.build(folder, spec)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertGreaterEqual(json.loads((folder / "t-check" / "check.json").read_text(encoding="utf-8"))["pages"], 3)

        spec["metrics"]["top"]["format"] = "money4"
        spec["blocks"] = [{"type": "kpis", "per_row": 5, "items": [{"metric": "top", "label": "Bir"}] * 5}, {"type": "text", "text": "Bitti."}]
        spec["sources"]["s"]["derive"] = {"dev": "tutar * 1000000000"}
        spec["metrics"]["top"]["agg"] = "sum:dev"
        result = self.build(folder, spec)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("overflow", result.stdout)
        self.assertTrue((folder / "t-DRAFT.pdf").exists())
        self.assertIn("earlier build", result.stdout)

    def test_table_title_stays_with_its_rows_and_contents_follow_the_pages(self):
        rows = "ay,tutar\n" + "".join(f"2026-01-{d % 28 + 1:02d},{d}.5\n" for d in range(12))
        table = {"type": "table", "title": "Uzun liste", "subtitle": "Tümü", "data": "s", "columns": [{"field": "ay", "label": "Gün", "format": "date"}, {"field": "tutar", "label": "Tutar", "format": "money2"}]}
        folder, spec = spec_with(rows, blocks=[{"type": "toc"}, *[table] * 9, {"type": "method"}, {"type": "section", "new_page": True, "title": "İki ek", "blocks": [table]}])
        self.addCleanup(shutil.rmtree, folder, True)
        result = self.build(folder, spec)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        import pymupdf
        with pymupdf.open(folder / "t.pdf") as document:
            contents = next(page.get_text() for page in document if "İki ek" in page.get_text())
        self.assertLess(contents.index("Veri ve yöntem"), contents.index("İki ek"))

    def test_title_alone_at_the_foot_is_caught(self):
        import pymupdf
        from prb import qa
        def span(text, top, size, font):
            return {"text": text, "size": size, "font": font, "box": pymupdf.Rect(50, top, 200, top + size)}
        theme = {"fonts": {"heading": {"family": "Archivo"}}}
        head, sub = span("Liste", 700, 12, "ABC+Archivo-SemiBold"), span("Tablo 7. Tarih sırasıyla", 716, 8.4, "Public")
        self.assertTrue(qa._check_heading("page 1", [head, sub], theme))
        self.assertFalse(qa._check_heading("page 1", [head, sub, span("Ocak", 740, 8.4, "Public")], theme))

    def test_documented_skeleton_builds_from_windows_1254_file(self):
        """The skeleton in references/spec-reference.md must work as printed, also with a Turkish Windows CSV."""
        guide = (ROOT / "references" / "spec-reference.md").read_text(encoding="utf-8")
        spec = json.loads(guide.split("```json", 1)[1].split("```", 1)[0])
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        rows = [f"{i};{i % 28 + 1:02d}.11.2026;1.2{i:02d},50;{'İptal' if i % 5 == 0 else 'Teslim'};{'Rafta bulunamadı' if i % 10 == 0 else 'Mağazada satılmış' if i % 5 == 0 else ''}" for i in range(40)]
        (folder / "siparis.csv").write_bytes("\r\n".join(["no;tarih;tutar;durum;neden", *rows]).encode("cp1254"))
        spec["blocks"][1]["higlight"] = "max"
        result = self.build(folder, spec)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((folder / "Iptal-raporu.pdf").exists(), result.stdout)
        self.assertIn("unknown setting higlight", result.stdout)

    def test_tampered_page_is_caught(self):
        """Change one digit in the HTML and print it again: the audit must notice."""
        from prb import browser, qa, render
        folder, spec = spec_with()
        self.addCleanup(shutil.rmtree, folder, True)
        context = context_for(spec, folder)
        page = folder / "p.html"
        page.write_text(render.document(context).replace("525", "535"), encoding="utf-8")
        browser.print_pdf(page, folder / "p.pdf")
        look = qa.inspect(folder / "p.pdf", context.theme, has_cover=False)
        problems = verify.audit_pdf(look["texts"], context.printed, context.used_metrics)["problems"]
        self.assertTrue(any("535" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
