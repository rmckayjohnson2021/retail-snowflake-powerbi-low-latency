# Retail Experiment Studio

**Test the upside. Protect the margin.**

A branded Power BI scenario report for evaluating promotions, supplier savings,
basket experiments, and price changes across 120 fictional stores. The two-page
report connects promotion assumptions to sales, contribution, and break-even.

![Actual Power BI Desktop Experiment Studio](../../../docs/images/reports/report4-1.png)

These are actual Desktop captures:
[opening view](../../../docs/images/reports/report4-1.png) ·
[comparison page](../../../docs/images/reports/report4-2.png).

## Open the report

1. Open [RetailExperimentStudio.pbip](RetailExperimentStudio.pbip) in Power BI
   Desktop on Windows. Keep its adjacent `.Report` and `.SemanticModel` folders.
2. On the first open, select **Home → Refresh → Schema and data**. All 31 Import
   tables decompress embedded snapshots; no account, credentials, source file,
   gateway, or Snowflake connection is needed.
3. Use **Fit to width** and scroll through the Experiment Studio. The second
   page, **Compare Scenarios**, contains three independent sets of assumptions.
4. In Desktop edit mode, select an action button and press **Ctrl+Enter** to run
   it, or use **Ctrl+click**. Slicers accept ordinary clicks. In the published
   report, action buttons use ordinary clicks.

This report's refresh and scenario interactions use **zero Snowflake warehouse
queries**. It is a local scenario snapshot, separate from the repository's live
connected performance comparison. No Power BI Service publication or website embed
has been performed.

## Explore a decision

- Choose a historical year, quarter, region, or store. The model scales the
  selected period's daily average to the chosen test duration.
- Change eight numeric assumptions: duration, exposure, price, gross volume,
  substitution, unit cost, variable expense, and fixed expense per active store.
  Enter `-5` for a 5% price decrease and `0.5` for a 0.5% variable expense.
- Compare modeled revenue with contribution after incremental test expenses.
  Follow the profit frontier, break-even hurdle, and reconciled driver bridge.
- Explore the price/volume decision surface, explicit lower/central/upper volume
  assumptions, regional context, and candidate-store economics.
- Open Compare Scenarios to edit alternatives A and B alongside the live case.
  The live controls and historical scope synchronize between pages. A and B are
  editable alternatives, not captured snapshots of a previous live scenario.

The opening case uses Q4 2026, all stores, four weeks, 30% exposure, −5% price,
+15% gross volume, 20% substitution, unchanged unit costs, 0.5% extra variable
expense, and $75 fixed expense per store. Rounded headline results are:

| Metric | Opening case |
| --- | ---: |
| Normalized baseline sales | $1,003,544.39 |
| Projected net sales | $1,022,812.45 |
| Contribution after test costs | $278,934.79 |
| Contribution change | −$16,814.24 |
| Break-even gross volume change | 44.09% |

The opening promotion case deliberately illustrates a useful distinction:
modeled sales growth can coexist with a contribution decline. The supplier
savings preset illustrates a different economic mechanism.

## Financial definitions

Let `N` and `C` be normalized baseline net sales and COGS, `S` active stores,
`e` exposure, `p` price change, `l` gross volume change, `k` substitution on
positive volume gains, `c` unit cost change, `v` extra variable expense rate,
and `f` one-time fixed expense per store. Percentage inputs become fractions.

```text
g = 1 + l − max(l, 0) × k
Projected sales = N × ((1 − e) + e × g × (1 + p))
Projected COGS = C × ((1 − e) + e × g × (1 + c))
Extra variable expense = N × e × g × (1 + p) × v
Fixed expense = S × f
Contribution = projected sales − projected COGS − extra variable expense − fixed expense
Contribution change = contribution − (N − C)
```

The bridge splits contribution change into volume, price, unit cost, variable
expense, and fixed expense. Lower and upper cases vary gross volume by ±5
percentage points. They are assumption cases, **not confidence intervals**.
Break-even can be negative or undefined; the report retains those outcomes.

This deterministic model does not estimate demand elasticity or causal uplift.
It does not include inventory constraints, seasonality beyond the selected
historical average, or existing operating expenses. Contribution is not operating
profit, and fictional store rankings are not recommendations about real stores.

## Implementation and validation

The project uses PBIP/PBIR report definitions and a TMDL semantic model, with
2,880 synthetic monthly store observations covering 2025–2026. Static page shells
carry the logo, typography, and layout; outcome values, driver plots, assumptions,
and scenario calculations remain data-driven. No third-party custom visual is
required.

Native comparison sets replace the HTML prototype's session pins. The dynamic
decision brief is readable in the report; the prototype's JSON download action
is not included. Region tiles show all stores in each region at the current
reference period and assumptions, while the ranked table honors selected scope.

Native arithmetic evidence is in
[experiment-studio-native.json](../../../docs/evidence/experiment-studio-native.json):
1,280 checks across 223 independently calculated scopes, all 344 measures,
live/A/B alternatives, 40 surface cases, and reconciliation of all 120 store
contributions, plus six independent top-eight ranking checks. Monetary assertions use a half-cent tolerance. These are
correctness checks, not response-time benchmarks.

[Desktop interaction evidence](../../../docs/evidence/experiment-studio-desktop.json)
records the representative UI checks separately from those arithmetic checks.

The self-contained project can be opened and edited in Power BI Desktop.
[Try the browser companion](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/#experiment)
for the same scenario economics on the website. The companion uses JavaScript;
this project uses the native Power BI engine.

## How this fits the wider performance story

The studio combines this decision-support report with measured data engineering.
A separate connected **Store Operations** comparison improved its matched
store-decision query from **1,718 ms to 13.9 ms median**, a **123× speedup**.
Monthly Snowflake summaries and a focused Import model produced the improvement;
all four tested queries improved by roughly **40–123×** with equivalent results.

The larger Snowflake source now represents **101 million sales lines** after an
external million-row delivery and a reconciled native refresh. The Experiment
Studio keeps its original portable **1M-derived monthly snapshot**, so its
scenario controls can be explored without a Snowflake account.

The **1,280 native checks above validate this report's financial arithmetic**.
The **123× benchmark measures the separate Store Operations model**. Together,
they demonstrate scenario design, tested calculations, and an executed approach
to improving retail reporting performance.

[See the measured optimization stages](../../../docs/100m-performance-showcase.md)
· [Explore the complete retail story](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/)
