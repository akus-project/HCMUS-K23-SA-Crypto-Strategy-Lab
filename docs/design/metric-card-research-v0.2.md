# Metric card research v0.2 — stat tiles with variation charts

**Status:** Approved design note (UI v0.2, 2026-12-08). Applies to the backtest metric band.
**Question:** how should each stat tile show the variation behind its headline value?

## What the research says

- A sparkline supports the headline number; it does not replace it. Keep it small, axis-less,
  and visually quieter than the value. Label the period so the shape is not mistaken for a
  precise time series.
- Choose the mark by the question the metric answers, not by habit:
  - continuous change → line or area
  - discrete counts → columns
  - distribution → histogram
  - drawdown → underwater area below a zero baseline
  - binary outcomes → win/loss marks
- Use one or two reference markers at most: a baseline and the last point. More markers
  defeat the purpose at this size.
- Keep a consistent height and margin across the row. Do not imply that differently scaled
  sparklines are directly comparable; the label and the value carry the scale.
- A baseline is what makes the shape readable: zero for returns and P&L, 50% for win rate,
  zero drawdown for the underwater curve.
- Missing history is not a flat line. Show an explicit unavailable or insufficient-history
  state.
- The sparkline is decorative if it has no period, no relationship to the headline value,
  and no baseline. It is signal when it shares the tile's period and explains the delta.

Sources: [PatternFly dashboard trend cards](https://www.patternfly.org/patterns/dashboard/design-guidelines/),
[Plotly sparkline guide](https://plotly.com/blog/sparkline-guide),
[Domo sparkline guide](https://www.domo.com/learn/charts/sparkline-chart),
[Stripe chart layout](https://docs.stripe.com/stripe-apps/patterns/chart-layout),
[SaaS metric card patterns](https://www.saasui.design/blog/saas-metric-kpi-card-ux-patterns),
[Stockio KPI card design](https://stockio.com/blog/dashboard-kpi-card-design).

## Metric-by-metric mapping

| Stat | Question | Mark | Baseline | Colour | Period label |
|---|---|---|---|---|---|
| Total return | How did the return vary week to week? | weekly return columns | 0% | positive / negative | weekly |
| Net P/L | How did weekly P/L vary? | weekly P/L columns | $0 | positive / negative | weekly |
| Win rate | Is the hit rate stable? | rolling line | 50% dashed | signal | rolling 10 |
| Max drawdown | How deep and how long was the pain? | underwater area | 0% | negative | underwater |
| Trades | When did activity cluster? | weekly columns | 0 | signal | weekly |
| Sharpe ratio | Is risk-adjusted return stable? | rolling histogram | — | accent | rolling 20 |

The six charts deliberately differ. Reusing one line shape for every metric is the
decorative default; each metric has a different data shape and should say so.

## Tile anatomy

```text
Label
Headline value                     (largest element, tabular)
[ small variation chart .......... ] period
Delta / comparison                 (smaller, muted or signed)
```

- Chart height: 30px. Line: 1.5px. Area: 12% opacity. Baseline: 1px dashed rule.
- Last point: 2px dot. No axes, gridlines, legends, or hover-only values.
- Period label: 12px mono, faint, placed to the right of the chart.
- The headline value stays the loudest element; the chart is secondary.

## States

- **Loading:** skeleton the same height as the tile, including the chart area.
- **No history:** the value with “No history for this period”; do not draw a flat line.
- **Stale:** amber rule and “as of” time; the chart remains visible but not presented as live.
- **Error:** inline message and retry, without collapsing the rest of the band.
- **Partial data:** show the available range and label it; do not interpolate silently.

## Accessibility

- Give each chart `role="img"` and an aria-label that states the trend and period, for
  example “Weekly total return change, positive and negative weeks”.
- Never rely on colour alone; the value, delta, and period text carry the meaning.
- Keep the chart out of the tab order; the headline value is the readable summary.

## Implementation note

The mockup uses one `renderSparkline` function with `line`, `area`, `bar`, `histogram`, and
`drawdown` modes. The metric band remains a single band with vertical rules; each item owns
its own chart type and period label. The headline is the current value; the graph shows the
change. No new backend data is implied: the charts use weekly returns and P/L, rolling win
rate, the drawdown series, weekly trade counts, and rolling Sharpe once those records exist.
