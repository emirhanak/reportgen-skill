---
name: reportgen-skill
description: ReportGen. Builds designer-grade A4 PDF reports from CSV, Excel or JSON data, with KPI cards, charts, colour-coded tables, executive summary, findings and action plan, then recalculates every number and checks every page. Use for any request for a report as PDF, e.g. "rapor hazırla", "PDF rapor", "yönetici özeti", "patrona sunacağım rapor", "iptal raporu", "iade raporu", "satış raporu", "stok raporu", "kârlılık raporu", "performans raporu", "toplantı dosyası", "business report", "executive summary", "monthly report", "KPI report", and for service, finance, project or operations reports. Not for slides, dashboards, invoices or contracts.
---

# ReportGen

You write the analysis as a JSON spec. The tool computes the numbers, draws the pages, prints an A4 PDF and refuses to call it ready when something is wrong. Turkish is the default language; English is supported.

`SKILL` below is this folder. Run from anywhere.

```bash
python "$SKILL/scripts/report.py" doctor                   # once per machine
python "$SKILL/scripts/report.py" profile data.xlsx        # before writing a word
python "$SKILL/scripts/report.py" build report.json --out DIR
```

Exit 0 gives `name.pdf`. Exit 2 gives `name-DRAFT.pdf` and a list of FAIL lines. Exit 1 means the spec or data is wrong; the message says where.

## Workflow

1. **Pin down the reader and the decision.** Who reads it, what should they decide, which period? Take it from the conversation; ask only if the answer changes the report.
2. **Profile every source file.** Check row count, date range, empty cells, duplicates, negative values and `number_locale` hints. Keep barcodes and order numbers as text. If a period is unfinished or a column is suspicious, the report must say so.
3. **Find the story before the layout.** Write the one-sentence answer, three or four findings that support it, and the actions that follow. Read `references/storytelling.md`, and the matching section of `references/playbooks.md`.
4. **Write the spec** next to the data. Start from the nearest example: `examples/e-ticaret/rapor.json` (Turkish, sales/cancel/stock/profit) or `examples/hizmet/report.json` (English, service, own brand). Every field is in `references/spec-reference.md`. Do not edit the examples; copy them.
5. **Build, then fix each FAIL at its cause.** Shorten a text, choose another chart, correct the data. Never loosen a check, delete a warning callout or mark a value as an assumption just to get READY.
6. **Look at every page.** Open `name-check/contact-sheet.png`, then each `page-NN.png`. READY means no measurable defect, not that the page is good. Use the list below.
7. **Deliver** the PDF with two or three sentences: the answer, the biggest caveat, what the reader has to decide.

## What the tool cannot know: check these yourself

- **Does each sentence match its number's scope?** "These three groups hold {{x}}" is false when the metric's filter covers four. Compare the metric's `where` with the words around it.
- **Is every claim without a digit true?** Titles such as "stable", "improved every month", "the largest three" and words such as "nine months" or "half" are not audited. Check each one against the table or `check.json`.
- **Does the action follow from the data?** Advice may not contradict a chart on another page.
- **Cause or coincidence?** Say "happened together" unless the data shows the cause.
- **Unfinished periods** look like a fall. Label them or leave them out.
- **Is the source itself right?** Recalculation proves the arithmetic, not the file.

Page check: the main message is clear in five seconds; the title states the conclusion; no colour without a meaning; nothing cramped or stranded; someone outside the job understands every term.

## Numbers are never typed

Text refuses loose digits. Use one of these:

- `{{metric}}` or `{{metric|pct1}}`: computed from the data.
- `[[15 dakika|Yönetimin hedefi]]`: a target or outside fact, with its reason. It is listed on the method page.

Add `checks` for identities that must hold, such as delivered + cancelled + returned = orders. Ratios in total rows must name a metric; the tool rejects summed percentages.

## Defaults

- Four to eight pages. Cover, summary, one page per question, actions, method.
- Theme `petrol`. `lacivert` for finance and public bodies, `bordo` for board papers. For the reader's own brand, see `references/design.md`.
- Plain words. Explain a measure the first time (`explain`, `read`, `define`). Write amounts the reader can picture: "14 TL left from every 100 TL".
- No blame. Describe the process that failed, not the person. Leave out customer names and other personal data unless the report needs them.

## Files

- `references/spec-reference.md`: blocks, charts, formats, queries
- `references/storytelling.md`: structure, titles, chart choice
- `references/playbooks.md`: sales, cancellations, returns, stock, profit, performance, and non-retail reports
- `references/design.md`: brand, colour, type, layout rules
- `tests/test_report.py`: run after changing any script: `python tests/test_report.py`
- Commands: `/report`, `/rapor`, `/reportgen` and `/reportgen-skill` all open this skill
- `LICENSE`: free to use, not to redistribute. `NOTICE.md`: origins and third-party licences
