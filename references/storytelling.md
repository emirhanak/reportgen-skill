# Turning data into a report people understand

## Order

1. **Answer.** What happened, in one sentence, on the cover.
2. **Summary page.** Three or four KPIs, three or four findings, the decision needed. A reader who stops here has the whole message.
3. **One page per question.** The heading is the reader's question ("Siparişi neden iptal ettik?"). Under it: one plain sentence, the main figure, the supporting table, and what it means.
4. **Actions.** Largest effect first. Each has an owner, a date and a measure.
5. **Limits and method.** What the data cannot show.

Cut anything that supports no finding. An interesting number without a consequence belongs in the data file.

## Titles say the conclusion

| Weak | Strong |
|---|---|
| Aylık iptal oranı | İptal oranı {{tepe_ay}} ayında {{tepe_oran}} oldu |
| Kategori performansı | Ayakkabı satıyor ama az bırakıyor |
| Stock analysis | Three groups hold more stock than they sell in nine months |

The subtitle carries the neutral description: measure, unit, period. If the data does not support a conclusion, say that in the title.

## Words

- Name things as the reader does. "Müşteride kalan satış", then "net ciro" if needed.
- Give a number something to stand against: last period, target, or share of the whole.
- Percentages of small counts mislead. Print the count as well: "8 siparişin 3'ü".
- Compare percentages in points. From 2% to 3% is one point, not "50% worse" without the base.
- `read` tells how to read the figure, not what it concludes.
- One idea per sentence. No "it should be noted", no praise for the report itself.

## Which chart

| Question | Use |
|---|---|
| Which is biggest? | `bars`, sorted |
| How did it change over time? | up to 12 points `columns`; more `lines` |
| What is it made of? | `stack`; two parts are often just a sentence |
| Where did the money go? | `waterfall` |
| Where and when does it cluster? | `heatmap` |
| Which items need which treatment? | `scatter` with quadrants |
| Exact values, several measures | `table` with one `bar` and one `state` column |
| One number | KPI card, or a sentence |

No pie, 3D or double axis. Two units need two charts. Start bars at zero (always done); use `zero: false` on lines only when small movements matter, and say so.

## Honest analysis

- Mix effect: an overall rate can worsen while every group improves. Check groups before explaining a total.
- Averages hide spread; use `median` for skewed values such as order amount or waiting time.
- Mark the last month when it is unfinished.
- State survivorship: a list of current products lacks the ones already delisted.
- If two sources disagree, report both and the gap. Do not pick the nicer one.
