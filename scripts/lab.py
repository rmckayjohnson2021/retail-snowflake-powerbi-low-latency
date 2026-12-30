"""Build synthetic retail tables, reconcile financials, and compare Snowflake SQL workloads."""
from __future__ import annotations

import argparse
import csv
import getpass
import hashlib
import json
import math
import os
import statistics
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCALES = (100_000, 1_000_000, 10_000_000, 100_000_000)
TABLES = {"baseline": "FACT_SALES_BASELINE", "ordered": "FACT_SALES", "aggregate": "AGG_SALES_DAILY"}
METRICS = ("TOTAL_ELAPSED_TIME", "EXECUTION_TIME", "COMPILATION_TIME",
           "BYTES_SCANNED", "PARTITIONS_SCANNED", "PARTITIONS_TOTAL",
           "PERCENTAGE_SCANNED_FROM_CACHE")
# This history lookup reads four metrics. Pruning and cache fields stay null
# here because those observations come from a separate telemetry source.
HISTORY_METRICS = ("TOTAL_ELAPSED_TIME", "EXECUTION_TIME", "COMPILATION_TIME", "BYTES_SCANNED")
SUMS = """SUM(F.NET_SALES) AS NET_SALES, SUM(F.COST_AMOUNT) AS COST_AMOUNT,
 SUM(F.QUANTITY) AS QUANTITY, SUM(F.DISCOUNT_AMOUNT) AS DISCOUNT_AMOUNT,
 SUM(F.PROMO_NET_SALES) AS PROMO_NET_SALES, SUM(F.LINE_COUNT) AS LINE_COUNT"""
QUERIES = {
    "week_store": """SELECT F.SALE_DATE, F.STORE_KEY, {sums}
FROM {table} F WHERE F.SALE_DATE >= '2026-07-01'::DATE
 AND F.SALE_DATE < '2026-07-08'::DATE AND F.STORE_KEY BETWEEN 1 AND 24
GROUP BY F.SALE_DATE,F.STORE_KEY ORDER BY F.SALE_DATE,F.STORE_KEY""",
    "month_department": """SELECT D.DEPARTMENT_NAME, {sums}
FROM {table} F JOIN DIM_DEPARTMENT D ON F.DEPARTMENT_KEY=D.DEPARTMENT_KEY
WHERE F.SALE_DATE >= '2026-11-01'::DATE AND F.SALE_DATE < '2026-12-01'::DATE
GROUP BY D.DEPARTMENT_NAME ORDER BY D.DEPARTMENT_NAME""",
    "quarter_region": """SELECT S.REGION, DATE_TRUNC('MONTH', F.SALE_DATE) AS MONTH_START, {sums}
FROM {table} F JOIN DIM_STORE S ON F.STORE_KEY=S.STORE_KEY
WHERE F.SALE_DATE >= '2026-10-01'::DATE AND F.SALE_DATE < '2027-01-01'::DATE
GROUP BY S.REGION, DATE_TRUNC('MONTH', F.SALE_DATE)
ORDER BY S.REGION, MONTH_START""",
    "year_over_year": """SELECT YEAR(F.SALE_DATE) AS CALENDAR_YEAR, F.DEPARTMENT_KEY, {sums}
FROM {table} F GROUP BY YEAR(F.SALE_DATE), F.DEPARTMENT_KEY
ORDER BY CALENDAR_YEAR,F.DEPARTMENT_KEY""",
}


def read_statements(name: str, rows: int) -> list[str]:
    if rows not in SCALES:
        raise ValueError(f"Choose a supported row count: {SCALES}")
    raw = (ROOT / "sql" / name).read_text(encoding="utf-8")
    return [s.strip() for s in raw.replace("{{ROW_COUNT}}", str(rows)).split("-- @statement") if s.strip()]


def query_sql(workload: str, variant: str) -> str:
    return QUERIES[workload].format(table=TABLES[variant], sums=SUMS)


def normalized_value(value):
    if isinstance(value, Decimal):
        return format(value.normalize(), "f") if value else "0"
    if isinstance(value, int):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def digest(rows) -> str:
    canonical = [[normalized_value(x) for x in row] for row in rows]
    return hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode()).hexdigest()


def p95(values):
    return sorted(values)[math.ceil(.95 * len(values)) - 1]


def summarize(rows):
    output = []
    for workload in QUERIES:
        for variant in TABLES:
            block = [x for x in rows if x["workload"] == workload and x["variant"] == variant]
            if not block:
                continue
            times = [x["client_ms"] for x in block]
            server = [x["TOTAL_ELAPSED_TIME"] for x in block if x.get("TOTAL_ELAPSED_TIME") is not None]
            scanned = [x["BYTES_SCANNED"] for x in block if x.get("BYTES_SCANNED") is not None]
            output.append(dict(workload=workload, variant=variant, repetitions=len(block),
                               client_p50_ms=round(statistics.median(times), 2),
                               client_p95_ms=round(p95(times), 2),
                               server_p50_ms=statistics.median(server) if len(server)==len(block) else None,
                               bytes_scanned_p50=statistics.median(scanned) if len(scanned)==len(block) else None))
    return output


def connection_options(connection_name=None):
    """Select a named connector profile or explicit environment configuration."""
    name = connection_name or os.environ.get("SNOWFLAKE_CONNECTION_NAME")
    kw = dict(login_timeout=120, network_timeout=1800,
              session_parameters={"QUERY_TAG": "retail_lab", "STATEMENT_TIMEOUT_IN_SECONDS": 120})
    if name:
        # A named profile supplies a complete connection configuration, avoiding a
        # mixture of profile settings and credentials for a different account.
        kw["connection_name"] = name
        return kw
    missing = [k for k in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_AUTHENTICATOR")
               if not os.environ.get(k)]
    if missing:
        raise SystemExit("Select --connection-name from local connections.toml, or set: " + ", ".join(missing))
    for parameter in ("account", "user", "role", "authenticator", "password", "passcode",
                      "token", "private_key_file", "private_key_file_pwd"):
        value = os.environ.get("SNOWFLAKE_" + parameter.upper())
        if value:
            kw[parameter] = value
    return kw


def connect(connection_name=None, prompt_password=False, prompt_mfa=False):
    # Lazy import permits offline unit tests without cloud dependencies.
    import snowflake.connector
    kw = connection_options(connection_name)
    if prompt_password:
        kw["password"] = getpass.getpass("Snowflake password (hidden, not saved): ")
    if prompt_mfa:
        kw["passcode"] = getpass.getpass("Authenticator code (hidden, not saved): ")
    try:
        return snowflake.connector.connect(**kw)
    except snowflake.connector.Error as exc:
        raise SystemExit(safe_error(exc)) from None


def safe_error(exc):
    """Connector messages can contain account endpoints; expose only an error code."""
    code = getattr(exc, "errno", None)
    suffix = f" (code {code})" if isinstance(code, int) else ""
    return f"Snowflake request failed{suffix}. Check local connection settings and authentication."


def check_connection(cur):
    """Read metadata without selecting/resuming a warehouse or changing objects."""
    cur.execute("SELECT CURRENT_VERSION(), CURRENT_REGION(), CURRENT_ROLE() IN ('SYSADMIN', 'ACCOUNTADMIN')")
    version, region, admin_role = cur.fetchone()
    report = dict(connected=True, snowflake_version=version, region=region,
                  administrator_role_selected=admin_role)
    cur.execute("SHOW WAREHOUSES LIKE 'RETAIL_LAB_WH'")
    columns = [d[0].lower() for d in cur.description]
    warehouses = [dict(zip(columns, row)) for row in cur.fetchall()]
    warehouse = next((row for row in warehouses if row.get("name") == "RETAIL_LAB_WH"), None)
    report["lab_warehouse_visible"] = warehouse is not None
    if warehouse is not None:
        report["warehouse_settings"] = {key: warehouse.get(key) for key in
                                        ("size", "state", "auto_suspend", "auto_resume", "generation")}
        report["resource_monitor_assigned"] = bool(warehouse.get("resource_monitor"))
    cur.execute("SHOW DATABASES LIKE 'RETAIL_ANALYTICS_LAB'")
    columns = [d[0].lower() for d in cur.description]
    report["lab_database_visible"] = any(dict(zip(columns, row)).get("name") == "RETAIL_ANALYTICS_LAB"
                                         for row in cur.fetchall())
    report["note"] = "Visibility does not verify object grants, edition, trial balance, or workload readiness."
    print(json.dumps(report, indent=2, default=str))
    return report


def execute_file(cur, name, rows, validate=False):
    for i, statement in enumerate(read_statements(name, rows), 1):
        print(f"{name} [{i}]", flush=True)
        cur.execute(statement)
        if validate:
            for check, violations in cur.fetchall():
                print(f"  {check}: {violations} violations")
                if violations is None or violations != 0:
                    raise RuntimeError(f"Validation failed: {check} ({violations})")


def context(cur):
    cur.execute("USE WAREHOUSE RETAIL_LAB_WH")
    cur.execute("USE SCHEMA RETAIL_ANALYTICS_LAB.ANALYTICS")


def require_lab_warehouse(cur):
    """Refuse baseline generation without the intended compute controls."""
    cur.execute("SHOW WAREHOUSES LIKE 'RETAIL_LAB_WH'")
    columns = [d[0].lower() for d in cur.description]
    warehouse = next((dict(zip(columns, row)) for row in cur.fetchall()
                      if dict(zip(columns, row)).get("name") == "RETAIL_LAB_WH"), None)
    if warehouse is None:
        raise RuntimeError("Run the reviewed laboratory setup before generating data.")
    checks = (
        str(warehouse.get("size", "")).upper().replace("-", "") == "XSMALL",
        str(warehouse.get("generation", "")) == "1" or warehouse.get("resource_constraint") == "STANDARD_GEN_1",
        str(warehouse.get("auto_suspend")) == "60",
        str(warehouse.get("auto_resume")).lower() == "true",
        str(warehouse.get("enable_query_acceleration")).lower() == "false",
        str(warehouse.get("max_cluster_count")) == "1",
        warehouse.get("resource_monitor") == "RETAIL_LAB_MONITOR",
    )
    if not all(checks):
        raise RuntimeError("Laboratory warehouse cost controls do not match the reviewed setup.")


def build_baseline(cur, rows):
    require_lab_warehouse(cur)
    cur.execute("USE ROLE SYSADMIN")
    context(cur)
    cur.execute("SHOW TABLES IN SCHEMA RETAIL_ANALYTICS_LAB.ANALYTICS")
    columns = [d[0].lower() for d in cur.description]
    names = {dict(zip(columns, row)).get("name") for row in cur.fetchall()}
    if names.intersection({"FACT_SALES", "AGG_SALES_DAILY"}):
        raise RuntimeError("Optimized tables already exist; reconcile the rebuild plan before replacing the baseline.")
    cur.execute("ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS=300")
    for name in ("02_dimensions.sql", "03_detail.sql"):
        execute_file(cur, name, rows)
    execute_file(cur, "03_validate_baseline.sql", rows, validate=True)


def fetch_history(cur, query_ids):
    # Query only this connection's own history. Missing/unavailable metrics remain null.
    selections = ", ".join(HISTORY_METRICS)
    found = {}
    for _ in range(3):
        slots = ",".join(["%s"] * len(query_ids))
        try:
            cur.execute(f"""SELECT QUERY_ID, {selections}
FROM TABLE(RETAIL_ANALYTICS_LAB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_SESSION(RESULT_LIMIT=>1000))
WHERE QUERY_ID IN ({slots})""", tuple(query_ids))
            found.update({r[0]: dict(zip(HISTORY_METRICS, r[1:])) for r in cur.fetchall()})
        except Exception as exc:
            print(f"Query History unavailable ({type(exc).__name__}); metrics may be null.")
            break
        if len(found) == len(query_ids):
            break
        time.sleep(3)
    return found


def benchmark(cur, reps, output):
    cur.execute("SELECT CURRENT_WAREHOUSE(), CURRENT_VERSION()")
    warehouse, snowflake_version = cur.fetchone()
    cur.execute("SHOW WAREHOUSES LIKE 'RETAIL_LAB_WH'")
    columns = [d[0].lower() for d in cur.description]
    wh_info = dict(zip(columns, cur.fetchone()))
    cur.execute("SELECT COUNT(*) FROM FACT_SALES")
    detail_rows = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM AGG_SALES_DAILY")
    agg_rows = cur.fetchone()[0]
    cur.execute("ALTER SESSION SET USE_CACHED_RESULT=FALSE")
    cur.execute("ALTER SESSION SET QUERY_TAG='retail_lab_benchmark'")
    rows, expected = [], {}
    # One unmeasured warm-up per variant and workload. Then rotate variant order
    # to reduce order bias; local warehouse cache is still possible and recorded.
    for workload in QUERIES:
        for variant in TABLES:
            cur.execute(query_sql(workload, variant))
            result = digest(cur.fetchall())
            if expected.setdefault(workload, result) != result:
                raise RuntimeError(f"Warm-up result mismatch: {workload}/{variant}")
    variants = list(TABLES)
    for rep in range(reps):
        for workload in QUERIES:
            for variant in variants[rep % 3:] + variants[:rep % 3]:
                started = time.perf_counter()
                cur.execute(query_sql(workload, variant))
                result_rows = cur.fetchall()
                elapsed = (time.perf_counter() - started) * 1000
                qid = cur.sfqid
                result = digest(result_rows)
                if result != expected[workload]:
                    raise RuntimeError(f"Result mismatch: {workload}/{variant}")
                row = dict(workload=workload, variant=variant, repetition=rep+1, query_id=qid,
                           client_ms=round(elapsed, 2), result_rows=len(result_rows), result_sha256=result)
                rows.append(row)
                print(f"{workload:18} {variant:10} {elapsed:9.1f} ms", flush=True)
    history = fetch_history(cur, [r["query_id"] for r in rows])
    for r in rows:
        r.update({m: history.get(r["query_id"], {}).get(m) for m in METRICS})
    output.mkdir(parents=True, exist_ok=True)
    with (output / "benchmark.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    metadata = dict(run_at=datetime.now(timezone.utc).isoformat(), snowflake_version=snowflake_version,
                    warehouse=warehouse, warehouse_size=wh_info.get("size"), detail_rows=detail_rows,
                    aggregate_rows=agg_rows, repetitions=reps, mode="warm warehouse; persisted result cache disabled",
                    history_rows=len(history), all_results_match=True, summary=summarize(rows))
    (output / "summary.json").write_text(json.dumps(metadata, default=str, indent=2), encoding="utf-8")
    print(f"Saved {output / 'benchmark.csv'} and summary.json; {len(history)}/{len(rows)} history rows.")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("check-connection", "build-baseline", "build", "validate", "benchmark"))
    p.add_argument("--connection-name", help="Named profile in the connector's local connections.toml")
    p.add_argument("--prompt-password", action="store_true", help="Read password securely in your terminal; never save it")
    p.add_argument("--prompt-mfa", action="store_true", help="Read a current authenticator code securely in your terminal")
    p.add_argument("--rows", type=int, choices=SCALES, default=100_000)
    p.add_argument("--reps", type=int, choices=range(3, 31), default=5)
    p.add_argument("--out", type=Path, default=ROOT / "results")
    p.add_argument("--confirm-rebuild", action="store_true", help="Acknowledge CREATE OR REPLACE in the isolated lab schema")
    args = p.parse_args(argv)
    if args.action in ("build", "build-baseline") and not args.confirm_rebuild:
        p.error("build replaces lab tables; pass --confirm-rebuild after reviewing the dedicated schema")
    with connect(args.connection_name, args.prompt_password, args.prompt_mfa) as conn:
        with conn.cursor() as cur:
            if args.action == "check-connection":
                try:
                    check_connection(cur)
                except Exception as exc:
                    raise SystemExit(safe_error(exc)) from None
                return
            if args.action == "build-baseline":
                build_baseline(cur, args.rows)
                return
            cur.execute("ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS=1800")
            if args.action == "build":
                for name in ("01_bootstrap.sql", "02_dimensions.sql", "03_detail.sql", "04_optimize.sql"):
                    execute_file(cur, name, args.rows)
                execute_file(cur, "05_validate.sql", args.rows, validate=True)
            else:
                context(cur)
                if args.action == "validate":
                    execute_file(cur, "05_validate.sql", args.rows, validate=True)
                else:
                    benchmark(cur, args.reps, args.out)


if __name__ == "__main__":
    main()
