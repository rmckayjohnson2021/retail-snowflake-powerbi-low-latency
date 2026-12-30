<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/brand/agiletech-logo-on-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/images/brand/agiletech-logo-on-light.png">
    <img src="docs/images/brand/agiletech-logo-on-light.png" alt="1:1 AgileTech Solutions" width="300">
  </picture>
</p>

# Retail Analytics Studio

**Understand the stores. Test the promotion. Keep the profit in view.**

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

![Measured source-query comparison over 100 million synthetic sales lines](docs/images/performance/100m-sql-comparison.png)

An external **one-million-row CSV** then grew the current source to **101 million
lines**. Its incremental summary updated 120 month/store groups and matched a
complete recomputation. Delivering the same file again loaded **zero extra rows**.
The [100M performance walkthrough](docs/100m-performance-showcase.md) explains
each change, its evidence, and where the larger model still needs native Power BI
measurements. SQL timings above measure source queries, not page rendering.

The earlier experiments show how the approach developed:

| Change | Why it matters | What was verified |
|---|---|---|
| **Establish a trustworthy baseline** | Faster reporting is useful when the totals still mean the same thing. | 10M sales lines, financial calculations, relationships, and aggregate reconciliation. |
| **Summarize common questions** | Daily totals can reduce repeated work over transaction detail. | 120 timed SQL queries with matching business results; some workloads improved and one aggregate median was slower. |
| **Process the changes** | A correction should not require rebuilding every historical total. | A change journal and Snowflake Streams maintained affected groups from 22 change records. Every batch matched a full recomputation. |
| **Prove a connected update** | A convincing report should also show how new data reaches it. | A separate CSV → Snowflake → Power BI test reconciled a correction, cancellation, two new sales, and duplicate delivery. |

In the final matched maintenance comparison, median client times were **2.55 s
for a full rebuild, 3.30 s for a procedure, and 2.40 s for the streamlined MERGE**.
The modest difference and overlapping ranges are part of the result. These are
SQL maintenance times, not Power BI page-load measurements.

The [troubleshooting README](docs/troubleshooting/README.md) explains what changed,
why the first incremental design was slower, and how query profiles guided the
next improvement.

## What runs today

The four reports use fixed Import snapshots derived from the original 1M-row
Snowflake source. Their models, filters, and scenarios run in Power BI Desktop.
Separate 10M and 100M datasets support the SQL tuning experiments; the current
large source has 101M rows after its external batch. Connected copies of Store
Operations are being validated separately from the four saved snapshot reports.

A small **connected proof** also ran through Snowflake's actual Power BI
connector: 100 initial sales lines became 101 active lines with **$6,313 sales**
and **$2,525.20 gross profit**. Only recent data refreshed; history stayed intact.
It demonstrates the update mechanism without turning the four saved reports
into live-connected models. [See the capture and reproduction steps](docs/ingestion-validation-plan.md).

All data is synthetic. The model uses familiar retail sales, store, product,
discount, and cost concepts; it does not extract SAP data. Service scheduling,
production concurrency, and end-to-end report latency are further validation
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
