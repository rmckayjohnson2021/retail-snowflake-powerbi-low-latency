"""Compare physical ordering and report-grain summaries over 100 million sales lines."""
from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import lab
from scale_studio import records

SCHEMA = 'RETAIL_ANALYTICS_LAB.PERFORMANCE_100M'
ROWS = 100_000_000
WH = 'RETAIL_LAB_WH'
MONITOR = 'RETAIL_LAB_MONITOR'
METRICS = ('NET_SALES', 'COST_AMOUNT', 'GROSS_SALES', 'DISCOUNT_AMOUNT',
           'PROMO_NET_SALES', 'QUANTITY', 'LINE_COUNT', 'BASKETS')
SUMS = ','.join(f'SUM(F.{name}) AS {name}' for name in METRICS)
DETAIL_COLUMNS = """SALE_DATE, STORE_KEY, NET_SALES, COST_AMOUNT, GROSS_SALES,
DISCOUNT_AMOUNT, PROMO_NET_SALES, QUANTITY, LINE_COUNT,
IFF(MOD(LINE_ID-1,5)=0,1,0)::NUMBER(18,0) AS BASKETS"""


def monitor(cur):
    cur.execute('USE ROLE ACCOUNTADMIN')
    m = next(x for x in records(cur, f"SHOW RESOURCE MONITORS LIKE '{MONITOR}'")
             if x['name'] == MONITOR)
    if (str(m['frequency']).upper() != 'NEVER' or
            str(m['notify_at']) != '80%' or
            str(m['suspend_at']) != '90%' or
            str(m['suspend_immediately_at']) != '100%' or
            not Decimal('0') < Decimal(str(m['credit_quota'])) <= Decimal('12')):
        raise RuntimeError('The showcase requires the cumulative twelve-credit stop controls.')
    cur.execute('USE ROLE SYSADMIN')
    return {k: str(m[k]) for k in ('credit_quota', 'used_credits', 'remaining_credits', 'frequency')}


def prepare(cur):
    """Apply the owner's bounded showcase budget without resetting prior usage."""
    cur.execute('USE ROLE ACCOUNTADMIN')
    m = next(x for x in records(cur, f"SHOW RESOURCE MONITORS LIKE '{MONITOR}'")
             if x['name'] == MONITOR)
    if str(m['frequency']).upper() != 'NEVER' or Decimal(str(m['credit_quota'])) > 12:
        raise RuntimeError('Unexpected existing monitor; no settings changed.')
    wh = next(x for x in records(cur, f"SHOW WAREHOUSES LIKE '{WH}'") if x['name'] == WH)
    if (wh['resource_monitor'] != MONITOR or int(wh['auto_suspend']) != 60 or
            int(wh['min_cluster_count']) != 1 or int(wh['max_cluster_count']) != 1 or
            str(wh.get('enable_query_acceleration')).lower() != 'false' or
            not (str(wh.get('generation')) == '1' or wh.get('resource_constraint') == 'STANDARD_GEN_1')):
        raise RuntimeError('Dedicated Gen1 single-cluster warehouse controls do not match.')
    if Decimal(str(m['credit_quota'])) < 12:
        cur.execute(f'ALTER RESOURCE MONITOR {MONITOR} SET CREDIT_QUOTA=12')
    m = monitor(cur)
    if Decimal(m['used_credits']) >= Decimal('10'):
        raise RuntimeError('Insufficient headroom for another showcase workload.')
    cur.execute(f"ALTER WAREHOUSE {WH} SET WAREHOUSE_SIZE='MEDIUM'")
    cur.execute(f'USE WAREHOUSE {WH}')
    cur.execute('ALTER SESSION SET USE_CACHED_RESULT=FALSE')
    cur.execute('ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS=600')
    cur.execute('ALTER SESSION SET STATEMENT_QUEUED_TIMEOUT_IN_SECONDS=60')
    cur.execute("ALTER SESSION SET QUERY_TAG='retail_studio_100m'")
    return m


def finish(cur):
    cur.execute('USE ROLE SYSADMIN')
    wh = next(x for x in records(cur, f"SHOW WAREHOUSES LIKE '{WH}'") if x['name'] == WH)
    if wh['state'] == 'STARTED':
        cur.execute(f'ALTER WAREHOUSE {WH} SUSPEND')
    cur.execute(f"ALTER WAREHOUSE {WH} SET WAREHOUSE_SIZE='XSMALL'")
    wh = next(x for x in records(cur, f"SHOW WAREHOUSES LIKE '{WH}'") if x['name'] == WH)
    return dict(state=wh['state'], size=wh['size'], monitor=monitor(cur))


def execute(cur, sql, result, label):
    started = time.perf_counter()
    cur.execute(sql)
    result.setdefault('steps', []).append(dict(step=label, client_seconds=round(time.perf_counter()-started, 3)))
    print(label + ': ' + str(result['steps'][-1]['client_seconds']) + 's', flush=True)


def totals(cur, source):
    cur.execute('SELECT COUNT(*),' + ','.join('SUM('+x+')' for x in METRICS) + ' FROM ' + source)
    row = cur.fetchone()
    return dict(rows=int(row[0]), **{k: str(v) for k, v in zip(METRICS, row[1:])})


def build(cur, result):
    cur.execute('CREATE SCHEMA IF NOT EXISTS ' + SCHEMA)
    cur.execute('USE SCHEMA ' + SCHEMA)
    expected = {'DIM_DATE', 'DIM_STORE', 'DIM_DEPARTMENT', 'DIM_PRODUCT',
                'FACT_SALES_BASELINE', 'FACT_SALES_ORDERED', 'STORE_MONTHLY'}
    existing = {x['name'] for x in records(cur, 'SHOW TABLES IN SCHEMA ' + SCHEMA)}
    if existing - expected:
        raise RuntimeError('Unexpected tables in the dedicated scale schema.')
    for name in ('DIM_DATE', 'DIM_STORE', 'DIM_DEPARTMENT', 'DIM_PRODUCT'):
        if name not in existing:
            execute(cur, f'CREATE TABLE {name} CLONE RETAIL_ANALYTICS_LAB.SCALE_10M.{name}', result, 'Clone '+name)
    if 'FACT_SALES_BASELINE' not in existing:
        sql = lab.read_statements('03_detail.sql', ROWS)[0].replace('CREATE OR REPLACE TABLE', 'CREATE TABLE', 1)
        execute(cur, sql, result, 'Generate 100M physical sales lines')
    if 'FACT_SALES_ORDERED' not in existing:
        execute(cur, 'CREATE TABLE FACT_SALES_ORDERED AS SELECT * FROM FACT_SALES_BASELINE ORDER BY SALE_DATE,STORE_KEY', result, 'Order detail by date and store')
    for name, table in (('REPORT_DETAIL', 'FACT_SALES_BASELINE'), ('REPORT_ORDERED', 'FACT_SALES_ORDERED')):
        cur.execute(f'CREATE OR REPLACE VIEW {name} AS SELECT {DETAIL_COLUMNS} FROM {table}')
    if 'STORE_MONTHLY' not in existing:
        execute(cur, f"CREATE TABLE STORE_MONTHLY AS SELECT DATE_TRUNC('MONTH',F.SALE_DATE)::DATE AS SALE_DATE,F.STORE_KEY,{SUMS} FROM REPORT_ORDERED F GROUP BY 1,2 ORDER BY 1,2", result, 'Build monthly store summary')
    cur.execute('CREATE OR REPLACE VIEW REPORT_MONTHLY AS SELECT * FROM STORE_MONTHLY')
    cur.execute("""CREATE OR REPLACE VIEW REPORT_DATE AS SELECT SALE_DATE,CALENDAR_YEAR,MONTH_NUMBER,
        TO_CHAR(SALE_DATE,'MMMM') AS MONTH_NAME,'Q'||TO_VARCHAR(QUARTER(SALE_DATE)) AS CALENDAR_QUARTER,
        QUARTER(SALE_DATE)::NUMBER(1,0) AS QUARTER_NUMBER FROM DIM_DATE""")
    cur.execute('CREATE OR REPLACE VIEW REPORT_STORE AS SELECT * FROM DIM_STORE')
    cur.execute('GRANT USAGE ON SCHEMA '+SCHEMA+' TO ROLE RETAIL_LAB_REPORTER')
    for name in ('REPORT_DETAIL', 'REPORT_ORDERED', 'REPORT_MONTHLY', 'REPORT_DATE', 'REPORT_STORE'):
        cur.execute('GRANT SELECT ON VIEW '+name+' TO ROLE RETAIL_LAB_REPORTER')
    validate(cur, result)


def validate(cur, result):
    cur.execute('USE SCHEMA '+SCHEMA)
    observed = {x: totals(cur, x) for x in ('REPORT_DETAIL', 'REPORT_ORDERED', 'REPORT_MONTHLY')}
    if observed['REPORT_DETAIL']['rows'] != ROWS:
        raise RuntimeError('Physical row count differs from the 100M initial baseline.')
    for metric in METRICS:
        if len({x[metric] for x in observed.values()}) != 1:
            raise RuntimeError('Source variants disagree on '+metric)
    cur.execute('SELECT HASH_AGG(*) FROM FACT_SALES_BASELINE'); before = cur.fetchone()[0]
    cur.execute('SELECT HASH_AGG(*) FROM FACT_SALES_ORDERED')
    if before != cur.fetchone()[0]:
        raise RuntimeError('The complete ordered-detail fingerprint differs.')
    checks = {
        'unique_line_ids': 'SELECT COUNT(*)-COUNT(DISTINCT LINE_ID) FROM FACT_SALES_BASELINE',
        'financial_arithmetic': '''SELECT COUNT_IF(NET_SALES!=GROSS_SALES-DISCOUNT_AMOUNT OR
            PROMO_NET_SALES!=IFF(PROMO_FLAG=1,NET_SALES,0) OR LINE_COUNT!=1 OR QUANTITY<=0)
            FROM FACT_SALES_BASELINE''',
        'dimension_keys': '''SELECT COUNT(*) FROM FACT_SALES_BASELINE F
            LEFT JOIN DIM_PRODUCT P ON F.PRODUCT_KEY=P.PRODUCT_KEY
            LEFT JOIN DIM_STORE S ON F.STORE_KEY=S.STORE_KEY
            LEFT JOIN DIM_DATE D ON F.SALE_DATE=D.SALE_DATE
            WHERE P.PRODUCT_KEY IS NULL OR S.STORE_KEY IS NULL OR D.SALE_DATE IS NULL
            OR P.DEPARTMENT_KEY!=F.DEPARTMENT_KEY''',
        'basket_grain': '''SELECT COUNT(*) FROM (SELECT BASKET_ID FROM FACT_SALES_BASELINE
            GROUP BY BASKET_ID HAVING COUNT(*)!=5 OR MIN(SALE_DATE)!=MAX(SALE_DATE)
            OR MIN(STORE_KEY)!=MAX(STORE_KEY) OR COUNT_IF(MOD(LINE_ID-1,5)=0)!=1)''',
    }
    result['checks'] = []
    for name, sql in checks.items():
        cur.execute(sql); violations = int(cur.fetchone()[0])
        if violations:
            raise RuntimeError('Scale validation failed: '+name)
        result['checks'].append(dict(check=name, violations=0))
        print(name+': passed', flush=True)
    result['sources'] = observed
    result['complete_row_fingerprints_match'] = True


def workloads():
    scope = {
        'year_region': ("YEAR(F.SALE_DATE),S.REGION", "F.SALE_DATE>='2025-01-01' AND F.SALE_DATE<'2027-01-01'"),
        'quarter_store': ("F.STORE_KEY", "F.SALE_DATE>='2026-10-01' AND F.SALE_DATE<'2027-01-01'"),
        'month_region': ("S.REGION", "F.SALE_DATE>='2026-11-01' AND F.SALE_DATE<'2026-12-01'"),
        'month_store': ("F.STORE_KEY", "F.SALE_DATE>='2026-11-01' AND F.SALE_DATE<'2026-12-01' AND F.STORE_KEY BETWEEN 1 AND 24"),
    }
    return {name: f'SELECT {group},{SUMS} FROM {{source}} F JOIN DIM_STORE S ON F.STORE_KEY=S.STORE_KEY WHERE {where} GROUP BY {group} ORDER BY {group}' for name, (group, where) in scope.items()}


def benchmark(cur, result, out, reps=10):
    cur.execute('USE SCHEMA '+SCHEMA)
    raw, hashes = [], {}
    variants = ('REPORT_DETAIL', 'REPORT_ORDERED', 'REPORT_MONTHLY')
    queries = workloads()
    for repetition in range(-1, reps):
        for workload, sql in queries.items():
            # Alternate direction to reduce a fixed execution-order advantage.
            for source in (variants if repetition % 2 == 0 else tuple(reversed(variants))):
                started = time.perf_counter()
                cur.execute(sql.format(source=source)); rows = cur.fetchall()
                elapsed = (time.perf_counter()-started)*1000
                digest = lab.digest(rows)
                if workload in hashes and hashes[workload] != digest:
                    raise RuntimeError('Matched query results disagree: '+workload)
                hashes[workload] = digest
                raw.append(dict(repetition=repetition, workload=workload, source=source,
                                query_id=cur.sfqid, client_ms=elapsed, result_rows=len(rows), digest=digest))
        print('Matched SQL repetition '+str(repetition+1)+'/'+str(reps), flush=True)
        (out/'sql-raw-private.json').write_text(json.dumps(raw, indent=2, default=str))
    # Query-history collection happens after timing, never inside the measured interval.
    history = records(cur, """SELECT QUERY_ID,TOTAL_ELAPSED_TIME,EXECUTION_TIME,COMPILATION_TIME,
        BYTES_SCANNED
        FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY_BY_SESSION(RESULT_LIMIT=>10000))""")
    by_id = {x['query_id']: x for x in history}
    for row in raw:
        row['history'] = by_id.get(row['query_id'])
    from advanced_tuning import profile
    profiles = []
    for row in raw:
        if row['repetition'] == 0:
            profiles.append(dict(workload=row['workload'], source=row['source'],
                                 query_id=row['query_id'], profile=profile(cur, row['query_id'])))
    (out/'sql-profiles-private.json').write_text(json.dumps(profiles, indent=2, default=str))
    (out/'sql-raw-private.json').write_text(json.dumps(raw, indent=2, default=str))
    summaries = []
    for workload in queries:
        for source in variants:
            block = [x for x in raw if x['repetition'] >= 0 and x['workload'] == workload and x['source'] == source]
            observed = [x['history'] for x in block if x['history'] is not None]
            summaries.append(dict(workload=workload, source=source, repetitions=len(block),
                client_median_ms=round(statistics.median(x['client_ms'] for x in block), 3),
                client_p95_ms=round(lab.p95([x['client_ms'] for x in block]), 3),
                history_observations=len(observed),
                **{k+'_median': statistics.median(x[k] for x in observed) if observed else None
                   for k in ('total_elapsed_time', 'bytes_scanned')}))
    result['sql_benchmark'] = dict(warehouse_size='Medium', warehouse_generation='Gen1',
        persisted_result_reuse=False, warmup_repetitions=1, measured_repetitions=reps,
        queries_measured=reps*len(queries)*len(variants), result_equivalence=True,
        cache_note='Warehouse data cache allowed; representative operator profiles recorded separately. No concurrent benchmark queries.', results=summaries)


def run(conn, phase, out):
    out.mkdir(parents=True, exist_ok=True)
    result = dict(observed_at_utc=datetime.now(timezone.utc).isoformat(), synthetic=True,
                  phase=phase, scope='100M connected performance showcase; SQL timing is not report rendering time')
    with conn.cursor() as cur:
        try:
            result['monitor_before'] = prepare(cur)
            if phase == 'build': build(cur, result)
            elif phase == 'benchmark': benchmark(cur, result, out)
            result['passed'] = True
        finally:
            result['restored'] = finish(cur)
            (out/(phase+'-summary.json')).write_text(json.dumps(result, indent=2, default=str)+'\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase', choices=('build', 'benchmark'))
    p.add_argument('--connection-name', default='retail_lab')
    p.add_argument('--prompt-password', action='store_true')
    p.add_argument('--out', type=Path, default=lab.ROOT/'.local/showcase-100m')
    a = p.parse_args()
    try:
        with lab.connect(a.connection_name, a.prompt_password) as conn:
            run(conn, a.phase, a.out)
    except Exception as exc:
        raise SystemExit(lab.safe_error(exc)) from None


if __name__ == '__main__': main()
