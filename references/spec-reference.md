# Spec reference

Paths in a spec are relative to the spec file. Unknown names stop the build with a list of valid ones.

## Skeleton

```json
{
  "meta": {"title": "İptal raporu", "org": "Mağaza", "date": "2026-12-27"},
  "theme": "petrol",
  "sources": {"o": {"file": "siparis.csv", "label": "Sipariş dökümü", "number_locale": "tr", "types": {"tutar": "number", "tarih": "date"}}},
  "datasets": {"neden": {"from": "o", "where": [["durum", "=", "İptal"]], "group": "neden", "agg": {"adet": "count"}, "sort": "-adet"}},
  "metrics": {
    "siparis": {"from": "o", "agg": "count"},
    "iptal": {"from": "o", "where": [["durum", "=", "İptal"]], "agg": "count"},
    "oran": {"calc": "iptal / siparis", "format": "pct1", "label": "İptal oranı", "define": "İptal edilen siparişlerin bütün siparişlere oranı."}
  },
  "cover": false,
  "blocks": [
    {"type": "summary", "headline": "Siparişlerin {{oran}} kadarı iptal", "kpis": [{"metric": "oran", "explain": "{{siparis}} siparişte {{iptal}} iptal."}], "findings": [{"title": "En sık sebep stok"}]},
    {"type": "chart", "kind": "bars", "title": "Sebepler", "data": "neden", "label": "neden", "value": "adet", "read": "Uzun çubuk, sık sebep."},
    {"type": "method"}
  ]
}
```

## meta

Required: `title`, `org`, `date` (ISO). Optional: `subtitle`, `period`, `author`, `footer`, `locale` (`tr` default, `en`), `currency` (`TRY` default, `USD`, `EUR`, `GBP` or any code), `file` (output name). `words` at the top level replaces interface labels, e.g. `{"decision": "Sizden beklenen"}`.

## sources

`file` (csv, tsv, json list, xlsx), `sheet`, `label` (shown under charts), `types` (`number`, `date`, `text`; default text), `number_locale` (`tr`, `en`, `auto`), `derive` (new columns: `{"kar": "tutar - maliyet"}`).

`auto` refuses ambiguous values such as `1.234`; set the locale. CSV may be UTF-8 or Windows-1254. Excel formulas are read as last saved.

## datasets

Either `rows` (typed in; avoid it) or a query:

- `from`: a source or an earlier dataset
- `where`: list of conditions, all must hold: `["durum", "=", "İptal"]`. Operators: `=`, `!=`, `>`, `>=`, `<`, `<=`, `between`, `in`, `contains`, `empty`, `notempty`
- `group`: a column, or `day:` `week:` `month:` `quarter:` `year:` `weekday:` + date column; a list for two keys. The output column of `month:tarih` is `month`
- `agg`: `count`, `sum:col`, `avg:col`, `min:col`, `max:col`, `median:col`, `distinct:col`, or `{"fn": "count", "where": [...]}`
- `calc`: `+ - * /`, `abs`, `min`, `max`, `round` over the row. Division by zero gives an empty value, printed as an en dash
- `sort`: `"month"` or `"-adet"`; `limit` with `other: "Diğer"` folds the tail correctly

A month without rows does not appear. Check for gaps before drawing a trend.

## metrics

One value each: `{"from", "agg", "where"}`, `{"from", "pick", "field"}`, `{"calc"}` over earlier metrics, or `{"value", "why"}` for a target. `pick`: `first`, `last`, `max:col`, `min:col`, a row number, or `col=value`. Extras: `format`, `label`, `define` (listed on the method page).

## checks

`{"name": "...", "left": "teslim + iptal + iade", "right": "siparis"}`; a mismatch fails the build.

## Formats

| Format | Turkish | English |
|---|---|---|
| `int`, `num0`–`num4` | 12.450 · 3,5 | 12,450 · 3.5 |
| `pct0`–`pct2` (0.037) | %3,7 | 3.7% |
| `pp1` (points) | 1,7 puan | 1.7 pp |
| `money0`–`money2` | 1.250 TL | $1,250 |
| `moneyc`, `compact` | 2,7 mn TL · 45 bin | $2.7M · 45K |
| `x1` | 1,4x | 1.4x |
| `date`, `datelong`, `month`, `monthlong` | 27.12.2026 · Ara 26 | 27 Dec 2026 · Dec 26 |

`+` in front prints the sign: `+pct1`. `text` leaves the value alone.

## cover

`false`, or `answer` (the report in one or two sentences) and `series` (`data`, `field`, `label`, `label_format`, `format`, `unit`): the bars on the cover are the real data.

## Blocks

| Type | Fields |
|---|---|
| `summary` | `headline`, `findings` [{`title`, `text`}], `kpis`, `decision` (text or list) |
| `section` | `title`, `lede`, `blocks`, `new_page`, `toc: false` to hide |
| `kpis` | `items`, `per_row` |
| `findings` | `items` [{`title`, `text`}] |
| `chart` | `kind`, `title`, `subtitle`, `read`, `source`, plus the chart's fields |
| `table` | `title`, `data`, `columns`, `total`, `subtitle`, `read` |
| `actions` | `items` [{`do`, `owner`, `due`, `why`, `impact`, `measure`, `priority`: high/medium/low}] |
| `callout` | `title`, `text`, `tone`: info/good/warn/bad |
| `columns` | `columns`: exactly two lists of blocks |
| `text`, `list` | `text` (string or list) / `items`; optional `title`; `**bold**`, `*italic*` |
| `terms` | `items` [{`term`, `text`}] |
| `toc`, `pagebreak`, `method` | none needed; `method` accepts `text` and `new_page` |

**KPI item**: `metric`, `label`, `format`, `explain`, `spark` {`data`, `field`}, `compare` {`metric`, `label`, `good`: up/down/none, `mode`: pct/pp/abs}. Use `pp` to compare two percentages.

**Table column**: `field`, `label`, `format`, `width` (percent), `style`:
- `bar`: bar in the cell. One per table, for the main measure
- `state`: needs `good` and `bad` limits; low-is-good is inferred when `good` < `bad`. The key is printed for you
- `heat`: shading; `tone: "bad"` when high is bad
- `delta`: signed change; `good`: up/down

`total`: per column `"sum"`, a metric name, or text.

## Charts

All take `format` and most take `height`. `tone` (good/warn/bad) and `highlight` (a name, a list, `max`, `min`) colour the point of the chart and grey the rest.

| Kind | Fields | Limits |
|---|---|---|
| `bars` | `data`, `label`, `value`, `share`, `target` | best under 15 rows |
| `columns` | `data`, `label`, `value` or `series`, `reference` {`metric`, `label`} | 3 series |
| `lines` | `data`, `label`, `value` or `series`, `reference`, `mark`, `zero: false` | 4 series, 3+ points |
| `stack` | `data`, `label`, `series` [{`field`, `name`, `tone`, `context`}], `mode`: share/value | 5 parts |
| `waterfall` | `steps` [{`label`, `metric`, `kind`: total/subtract/add}] | steps must add up |
| `heatmap` | `data`, `row`, `column`, `value`, `column_format` | one row per cell |
| `scatter` | `data`, `label`, `x`, `y` {`field`, `name`, `format`}, `split_x`, `split_y` (metrics), `quadrants` (4 names) | about 12 points |

`label_format` formats dates on the axis, e.g. `month`.

## What the build checks

- Every dataset and metric is calculated again with pandas and compared.
- Every number printed in the PDF must come from the data, the metadata or a declared assumption.
- A4 size, margins, embedded fonts, text contrast, clipped or overlapping text, headings stranded at the foot of a page, nearly empty pages.

It does not check placement (a right number beside the wrong name) or interpretation.

## Common messages

| Message | Do |
|---|---|
| number … is typed by hand | make it a metric, or declare it with a reason |
| overflow, or label does not fit | shorten the text, use `moneyc`, or a full-width chart |
| steps add up to … | a cost is missing from the waterfall |
| ambiguous number | set `number_locale` |
| page … only …% full | move a block up or remove `new_page` |
