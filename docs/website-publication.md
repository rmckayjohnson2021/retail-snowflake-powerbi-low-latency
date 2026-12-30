# Retail Analytics Studio online

[Explore the studio](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/)
and [try the performance investigation](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/performance/).

The website includes the scenario companion, five saved Power BI Desktop
captures, four native report downloads, SQL results, and investigation tools.

The companion runs JavaScript against the same monthly store snapshot and
financial definitions as the native Experiment Studio. The native project runs
DAX in Power BI Desktop. The website is not a Power BI Service embed.

This repository contains the final Experiment Studio and core engineering code.
The operational report projects are distributed in the website download. The
website generates that ZIP from the saved local reports; it is not stored in Git.

The report snapshots derive from the original 1M source. The 10M SQL benchmark
is separate. Live Snowflake connector refresh, external-source ingestion,
incremental updates, and native latency need their own validation. See the
[ingestion plan](ingestion-validation-plan.md).

Website implementation: `scripts/build-retail-studio.py` and
`docs/retail-studio-publication.md` in the existing `1to1-agiletech-cloudflare`
repository, on its `codex/project-portfolio` branch.
