# Public retail solution

The portfolio case study is designed for retail teams and employers generally:

- [Retail Analytics Studio](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/)
- [Performance investigation](https://www.1to1agiletechsolutions.com/portfolio/retail-analytics-studio/performance/)

The website hosts a browser scenario companion, actual native Desktop captures,
a four-project Power BI source ZIP, sanitized SQL evidence, and downloadable
performance runbooks and capture tools. Portfolio discovery, site search, and
sitemap entries are maintained in the existing website repository.

The browser companion executes JavaScript using the native report's embedded
2,880-row monthly snapshot and financial definitions. It is distinct from the
native Power BI engine. It has its own independent Decimal reconciliation cases.
Native projects are downloadable for Desktop; Power BI Service publication and
an actual Power BI report iframe are separate future deployment work.

The website packager uses a selected committed source snapshot, records that
commit and the ZIP checksum, and includes four explicit native project prefixes.
Working Desktop edits are preserved locally rather than swept into a release.
Credentials, account endpoints, local designs, PBIX caches, private telemetry,
and interview correspondence remain excluded.

The report snapshots still derive from the original 1M source. The isolated 10M
SQL experiment, its workload-dependent timings, and the fictitious thirty-minute
incident exercise are identified separately. No employer production outcome,
SAP integration, or unmeasured native latency improvement is claimed.

Website implementation and deployment instructions live in the existing
`1to1-agiletech-cloudflare` repository at `docs/retail-studio-publication.md`.
The site builder reads tracked report assets and public evidence; it needs no
Snowflake access. Visitors cannot run warehouse workloads through the website.
