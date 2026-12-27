# Playbooks

Each lists the question, measures, figures and traps. Take what the data supports; skip the rest and say what is missing.

## Satış (sales)

- **Question:** Where does growth or loss come from: more orders, larger baskets, or price?
- **Measures:** orders, delivered revenue (cancelled and returned excluded), average basket, units per order, discount rate.
- **Figures:** monthly `columns` with the target; category `table` (revenue bar, change delta); `heatmap` weekday × category.
- **Traps:** gross versus delivered revenue; VAT included or not; campaign days; comparing an unfinished month.

## Sipariş iptali (cancellations)

- **Question:** Which cancellations could we have prevented, and what stops them?
- **Measures:** cancellation rate = our cancellations / all orders of the same period; lost sales; penalties; repeat products.
- **Split first:** seller, customer, platform. Only the seller's belong in "our" rate.
- **Figures:** monthly rate with limit; reasons `bars`; reason × month `heatmap`; table of repeat products; for a few dozen cases a table with one line per case and its cause.
- **Causes to separate:** not on the shelf, sold in the shop, returned but not back on the shelf, counting error, wrong size or colour, damaged, late dispatch.
- **Traps:** the reason chosen on the marketplace is often not the real one, so show "unknown" as its own group; date by order or by cancellation, and say which. Describe the process, never name an employee.

## İade (returns)

- **Question:** Which products come back, why, and what does it cost?
- **Measures:** return rate = returned / delivered (state the base); cost of two-way shipping; share resellable; days until back on sale.
- **Figures:** reasons `bars`; category `table` with rate `heat`; `stack` of reasons per category; size × model `heatmap` for fit problems.
- **Traps:** returns arrive weeks after the sale, so recent months look better than they are. Compare by order month and mark immature months.

## Stok (stock)

- **Question:** Where is money asleep, and what will run out?
- **Measures:** stock at cost; months of cover = stock / monthly sales; dead stock (no sale in the period); sell-through; broken size runs; system versus shelf difference.
- **Figures:** `scatter` sales × stock with quadrants; `table` by tied-up money with cover `state`; `bars` of ageing.
- **Traps:** zero sales gives no cover value, so list those separately; season; items counted twice or not counted; cost missing.

## Kârlılık (profitability)

- **Question:** What is left of every 100 TL, and which products lose money?
- **Measures:** revenue − product cost − commission − shipping − returns − advertising − penalties; margin on revenue; number and total of loss-making products.
- **Figures:** `waterfall`; category `table` with margin `state`; `scatter` revenue × margin; `bars` of the largest losses.
- **Traps:** cost and price must both include or both exclude VAT; say which costs are missing; margin on revenue is not mark-up on cost.

## Performans (store, team, channel)

- **Question:** Are we meeting the promise, and where not?
- **Measures:** on-time dispatch, cancellation and return rates, rating, answer time, sales against target.
- **Figures:** KPI cards with `compare`; `table` with `state` limits; `lines` for at most four units; `bars` with `target`.
- **Traps:** rank by rate only above a minimum volume; compare people only on what they control.

## Outside retail

- **Service / support:** volume, waiting time, solved first time, reopened. See `examples/hizmet`.
- **Finance:** budget versus actual `table` with `delta`; `waterfall` from last to this period; cash runway as a KPI.
- **Project:** decision needed first; milestones as a `table` with `state`; risks as `actions` with owner and date.
- **Survey:** number of answers and response rate up front; `stack` for scales; never report percentages on fewer than about 30 answers without the counts.
- **Audit / operations:** finding, evidence, consequence, action. One `callout` per serious finding.

## Meeting pack

For a talk: cover, summary, at most three evidence pages, actions. Put case lists in an Excel file next to the PDF.
