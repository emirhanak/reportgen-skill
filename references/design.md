# Design

The look is that of a printed annual review: white paper, one brand colour, narrow headings, tabular figures, rules instead of boxes. The stylesheet handles it; these are the choices left to you.

## Brand

Save a brand once and reuse it: `"theme": "marka.json"`.

```json
{
  "preset": "petrol",
  "name": "Marka",
  "brand": "#5B2A4E",
  "logo": "logo.svg",
  "categorical": ["#006F9A", "#C9741A", "#6B4FA3", "#3F8F4F"],
  "fonts": {
    "heading": "Literata",
    "body": {"family": "Marka Sans", "files": {"400": "MarkaSans-Regular.ttf", "700": "MarkaSans-Bold.ttf"}}
  }
}
```

- `brand` paints the cover, the decision box and headings. Lighter tints and readable text colours are derived from it.
- `logo` (SVG, PNG, JPG) stands on the brand colour: use the light version.
- `categorical` is optional. The build rejects colours that are too pale or that merge for colour-blind readers.
- Bundled fonts: `Archivo-Narrow`, `PublicSans`, `Literata`. All cover Turkish. Your own font needs ç ğ ı İ ö ş ü, a licence that allows embedding, and ideally tabular figures.
- Only use a logo or brand the reader's organisation owns. Never present a report as another organisation's.

## Colour

Colour always means something. Brand: identity. Categorical: which series. Green, amber, red: good, watch, problem, always with a shape so it survives black-and-white printing. Grey: context. One red item per figure draws the eye; five do not.

## Layout

- One message per page, one full-width figure per page plus support.
- Pairs in `columns` should be about the same height.
- Use `new_page` for a new question, not to fill space. White space at the foot of a page is fine; a page with three lines is not.
- At most one KPI row per page and one decision box per report.
- Tables: sort by what matters, 12 rows or fewer, tail in "Diğer". Seven columns is the comfortable limit.
- Avoid: emoji, icons as decoration, gradients, shadows, rounded cards inside cards, coloured stripes beside text, every number in a card.

## Reading the previews

Check at 100%: labels against bars and lines, wrapped headings with one stray word, columns of figures aligned, same kind of thing looking the same on every page. Then print one page in grey if the reader will.
