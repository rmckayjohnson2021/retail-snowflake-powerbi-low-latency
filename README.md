<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/brand/agiletech-logo-on-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/images/brand/agiletech-logo-on-light.png">
    <img src="docs/images/brand/agiletech-logo-on-light.png" alt="1:1 AgileTech Solutions" width="300">
  </picture>
</p>

# Retail Analytics Studio

**Understand the stores. Test the promotion. Keep the profit in view.**

**123× faster on the native Power BI store-decision query**

That is the measured baseline-to-optimized improvement over the same 100M-line
source: **99.2% less query wait**, using monthly summaries and an imported decision model. The current
source now contains **101 million sales lines** after a verified external delivery.
[See the native comparison and evidence](docs/100m-performance-showcase.md#5-carry-the-improvement-into-power-bi).

Four working Power BI reports turn retail sales data into practical questions:
which stores need attention, which promotions protect margin, and what would
make a proposed change worth trying? Behind the reports, a Snowflake implementation
shows how to check the data, handle updates, and investigate slow reporting.

**[Explore the website](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/)**
· **[Try a promotion scenario](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/#experiment)**
· **[Troubleshooting & optimization](docs/troubleshooting/README.md)**

| Retail dataset | Business scope | Working reports |
|---|---|---|
| **100 million** validated baseline sales lines; **101 million** after an external delivery | **120** fictional stores · **12,000** products | **3** operational reports + **1** Experiment Studio |

## The performance result, at a glance

![Measured performance: 123 times faster native store-decision query, 6.7 times faster regional Snowflake query, 94 percent fewer partitions scanned, and 100 million sales lines represented by 2,880 monthly facts](docs/images/performance/performance-results.png)

The improvement came from **removing repeated work at each layer**: organize
detail so date filters skip history, calculate reusable monthly totals in
Snowflake, then serve frequent store comparisons from a focused Power BI Import
model. The full transaction history remains available in Snowflake.

| Measured improvement | Before → after | Why it matters |
|---|---|---|
| **123× faster native store-decision query** | 1,718.0 → **13.9 ms median** | Less query wait when comparing store performance; a **99.2% reduction** for this query. |
| **6.7× faster regional Snowflake query** | 826.5 → **123 ms median** | Prepared monthly totals avoid repeatedly calculating the same answer over transaction detail. |
| **94% fewer detail partitions scanned** | 64 → **4** in a representative monthly query | A date filter skips most unrelated physical partitions. |
| **34,722× fewer fact rows for monthly reporting** | 100,000,000 sales lines → **2,880 monthly store rows** | Supported store comparisons use a small, purpose-built fact table; detail stays at the source. |

**240 measured query timings** across the two engines support the comparison.
All **20,724 returned-value and label comparisons** in the native test matched.
These are model-query and source-query measurements, each with its own clock.
The row reduction changes reporting grain; it is not a byte-compression ratio.
Page rendering, production concurrency, and a production thirty-minute incident
remain separate validation work.

## Start with a decision

The **Retail Experiment Studio** is the centerpiece. Change a promotion's price,
duration, reach, expected volume, or supplier savings and see how the economics
move. Compare three scenarios, explore 40 price/volume combinations, and find the
sales lift needed to break even.

![Retail Experiment Studio in Power BI Desktop, with promotion assumptions, contribution drivers, store comparisons, and a sensitivity grid](docs/images/reports/report4-1.png)

The opening example makes the decision concrete: projected sales rise by about
**$19,268**, but contribution falls by **$16,814** after test expenses. More revenue
alone does not make it a better promotion. The report explains the drivers and
the break-even hurdle.

<details>
<summary><strong>See three scenarios side by side</strong></summary>

![Native Power BI comparison of the live scenario and two independent alternatives](docs/images/reports/report4-2.png)

Each alternative has its own assumptions. The comparison makes it easier to
discuss the tradeoff rather than remember numbers from earlier selections.

</details>

The model's arithmetic passed **1,280 native Power BI correctness checks**.
These check the calculations; they do not predict customer demand or prove
promotional lift.

## Choose how to explore

1. **Try it in your browser.** The [scenario companion](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/#experiment)
   needs no installation. It uses the same scenario economics in a separate
   browser implementation.
2. **Open the Power BI reports.** [Download all four projects](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/#downloads)
   or use the source links below. The [Power BI guide](powerbi/README.md) explains
   first-open refresh and expected totals.
3. **Inspect the engineering.** Start with the [troubleshooting README](docs/troubleshooting/README.md)
   for the investigation, incremental improvements, practical tips, and evidence.

## Four reports, one retail story

| Report | Question it helps answer | Editable project |
|---|---|---|
| **01 · Executive Retail Overview** | Where are sales and profit moving, and which regions deserve attention? | [Executive Overview](powerbi/dashboards/executive-overview/ExecutiveOverview.pbip) |
| **02 · Store Operations** | Which stores lag the chain, and is growth translating into margin? | [Store Operations](powerbi/dashboards/store-operations/StoreOperations.pbip) |
| **03 · Promotion & SKU Performance** | How do discounts, product mix, and promotional sales affect profit? | [Promotion Performance](powerbi/dashboards/promotion-performance/PromotionPerformance.pbip) |
| **04 · Retail Experiment Studio** | What would a proposed promotion need to achieve to improve contribution? | [Experiment Studio and guide](powerbi/reports/experiment-studio/README.md) |

<details>
<summary><strong>View the three operational reports</strong></summary>

### Executive Retail Overview

Sales, gross profit, weighted margin, regional comparisons, and monthly trends.

![Executive Retail Overview running in Power BI Desktop](docs/images/reports/report1.png)

### Store Operations

Store performance, basket value, margin comparisons, and regional patterns.

![Store Operations running in Power BI Desktop](docs/images/reports/report2.png)

### Promotion & SKU Performance

Promotional mix, discounts, weighted margins, and product-level comparisons.

![Promotion and SKU Performance running in Power BI Desktop](docs/images/reports/report3.png)

</details>

These are screenshots of saved native Power BI reports.

## Improve the data flow, one change at a time

The larger source comparison now puts **100 million physical sales lines**
behind the retail questions. Date ordering reduced a monthly detail scan from
64 partitions to 4. A monthly store summary answered the broad regional question
in **123 ms instead of 826.5 ms**: **6.7× faster median Snowflake query duration**,
with the same financial results.

<details>
<summary><strong>See the measured Snowflake source-query comparison</strong></summary>

![Measured source-query comparison over 100 million synthetic sales lines](docs/images/performance/100m-sql-comparison.png)

</details>

**The next change improved native Power BI query medians by 40–123×.**
The store-decision query took **1,718 ms** over transaction detail, **1,046 ms**
over the source summary, and **13.9 ms** with that summary imported. The same
business calculations matched across all three variants, with ten measured
repetitions and the local semantic cache cleared before each query.

The gains extend across every tested business question:

| Power BI question | Detail DirectQuery | Summary DirectQuery | Imported summary | Speedup vs. detail |
|---|---:|---:|---:|---:|
| Chain totals | 292.7 ms | 192.0 ms | **7.4 ms** | **40×** |
| Regional performance by year | 533.4 ms | 292.5 ms | **7.4 ms** | **72×** |
| Store performance by year | 540.3 ms | 323.9 ms | **11.3 ms** | **48×** |
| Store-decision comparison | 1,718.0 ms | 1,046.5 ms | **13.9 ms** | **123×** |

Values are medians, rounded for display. Each variant had ten measured runs;
the native comparison used sequential variant blocks. Ratios use unrounded values.

![Actual native Power BI query medians for detail, source summaries, and an imported summary](docs/images/performance/100m-native-powerbi.png)

These are measured model-query round trips, separate from page rendering. The
imported fact has **2,880 monthly rows**; the transaction history stays in Snowflake.

An external **one-million-row CSV** then grew the current source to **101 million
lines**. Its incremental summary updated 120 month/store groups and matched a
complete recomputation. Delivering the same file again loaded **zero extra rows**.
The [100M performance walkthrough](docs/100m-performance-showcase.md) explains
each change and its evidence, including native refresh reconciliation at
**$2.691 billion in sales** after the delivery.

<details>
<summary><strong>See the connected Store Operations report after the delivery</strong></summary>

![Saved native Store Operations report connected to the 101M-row current source through a monthly Import summary](docs/images/reports/connected-store-101m.jpg)

The page has the 2026 filter selected. Its $1.36 billion sales and $412.99 million
gross profit reconcile with that year; the two-year current source totals are larger.

</details>

| Change | Why it matters | What was verified |
|---|---|---|
| **Establish a trustworthy baseline** | Faster reporting is useful when the totals still mean the same thing. | 100M physical lines, financial calculations, relationships, whole baskets, and matching detail fingerprints. |
| **Give dates a useful layout** | Period filters can skip unrelated history. | A representative month scanned 4 of 64 detail partitions; one ordered query remained slower. |
| **Use a focused decision model** | Common store questions can use prepared monthly totals. | 120 matched source timings and 120 native Power BI timings, with equivalent answers. |
| **Deliver and reconcile the next batch** | New sales should arrive without duplicating old ones. | A million-row external delivery, 120 monthly groups maintained, native totals reconciled, and zero extra rows on repeat delivery. |

The [troubleshooting README](docs/troubleshooting/README.md) explains what changed,
including the earlier 10M journal experiment, why its first incremental design
was slower, and how query profiles guided the next improvement.

## What runs today

The four reports use fixed Import snapshots derived from the original 1M-row
Snowflake source. Their models, filters, and scenarios run in Power BI Desktop.
Separate 10M and 100M datasets support the SQL tuning experiments; the current
large source has 101M rows after its external batch. A separate connected Store
Operations copy now runs on its monthly summary, has reconciled native values,
and was saved and reopened successfully.

An earlier [small connected proof](docs/ingestion-validation-plan.md) also checks
corrections, cancellations, duplicate delivery, and selective recent-table refresh.
It remains separate from the larger native comparison and the original four reports.

All data is synthetic. The model uses familiar retail sales, store, product,
discount, and cost concepts; it does not extract SAP data. Service scheduling,
production concurrency, and end-to-end page-rendering latency are further validation
steps. [Implementation status](docs/solution-status.md) records the details.

## Find your way around

| Location | What's there |
|---|---|
| [powerbi/](powerbi/) | The four native projects, model guidance, and theme |
| [sql/](sql/) | Data generation, reconciliation, aggregates, and diagnostic queries |
| [scripts/](scripts/) | Ingestion, tuning comparisons, report generation, and scenario arithmetic |
| [docs/troubleshooting/](docs/troubleshooting/) | Slow-report investigation, optimization steps, and practical tips |
| [docs/evidence/](docs/evidence/) | Recorded validation, SQL samples, and selected operator statistics |

Local checks run without Snowflake compute:

```powershell
python -m unittest discover -s tests -v
```

Cloud setup and reproduction are described in the
[connection guide](docs/snowflake-connection.md) and
[10M scale guide](docs/scale-and-low-latency.md).
The [100M comparison](docs/100m-performance-showcase.md) contains the larger
source results and million-row delivery.

## Let's talk retail analytics

<table>
<tr>
<td width="112"><a href="https://www.1to1agiletechsolutions.com/about/"><img src="docs/images/people/ryan-johnson.png" alt="Ryan Johnson" width="96"></a></td>
<td><strong>Ryan Johnson</strong><br>Founder &amp; Lead Product Strategist · 1:1 AgileTech Solutions<br><br>I built this studio to make the work easy to explore and the engineering easy to examine. Have a reporting challenge or an analytics role to discuss?<br><br><a href="https://www.1to1agiletechsolutions.com/contact/">Start a conversation</a> · <a href="https://www.linkedin.com/in/mckayjohnson/">Connect on LinkedIn</a></td>
</tr>
</table>
