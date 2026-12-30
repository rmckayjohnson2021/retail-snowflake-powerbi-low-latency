"""Build and measure the isolated 10M-row dataset alongside the original ANALYTICS source."""
from __future__ import annotations
import argparse
import json
import re
import time
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import lab

ROWS=10_000_000
SCHEMA='RETAIL_ANALYTICS_LAB.SCALE_10M'
EXPECTED={'DIM_DATE','DIM_STORE','DIM_DEPARTMENT','DIM_PRODUCT','FACT_SALES_BASELINE','FACT_SALES','AGG_SALES_DAILY'}

def records(cur,sql):
    cur.execute(sql)
    keys=[d[0].lower() for d in cur.description]
    return [dict(zip(keys,row)) for row in cur.fetchall()]

def monitor(cur):
    # The monitor is owned by ACCOUNTADMIN; temporarily use it only for SHOW.
    cur.execute('USE ROLE ACCOUNTADMIN')
    try:
        m=next(x for x in records(cur,"SHOW RESOURCE MONITORS LIKE 'RETAIL_LAB_MONITOR'") if x['name']=='RETAIL_LAB_MONITOR')
    finally:cur.execute('USE ROLE SYSADMIN')
    if str(m.get('frequency')).upper()!='NEVER' or str(m.get('suspend_at'))!='90%' or str(m.get('suspend_immediately_at'))!='100%':
        raise RuntimeError('The cumulative resource-monitor stop controls must remain enabled.')
    if not Decimal('0') < Decimal(str(m['credit_quota'])) <= Decimal('2'):
        raise RuntimeError('This bounded run requires a cumulative monitor ceiling of at most two credits.')
    return {k:str(m[k]) for k in ['credit_quota','used_credits','remaining_credits','frequency']}

def headroom(cur):
    m=monitor(cur)
    if Decimal(m['credit_quota'])*Decimal('.9')-Decimal(m['used_credits'])<Decimal('.25'):
        raise RuntimeError('Less than 0.25 credits remain before the monitor suspend threshold.')
    return m

def fingerprint(cur):
    cur.execute('SELECT COUNT(*),SUM(NET_SALES),SUM(COST_AMOUNT),SUM(QUANTITY),HASH_AGG(*) FROM RETAIL_ANALYTICS_LAB.ANALYTICS.FACT_SALES_BASELINE')
    return tuple(cur.fetchone())

def validate(cur,filename):
    checks=[]
    for sql in lab.read_statements(filename,ROWS):
        cur.execute(sql)
        for name,count in cur.fetchall():
            if count is None or count!=0:raise RuntimeError('Scale validation failed: '+name)
            checks.append({'check':name,'violations':int(count)})
    print(filename+': '+str(len(checks))+' checks passed',flush=True)
    return checks

def run(conn,output:Path,reps=10,benchmark=False):
    output.mkdir(parents=True,exist_ok=True)
    with conn.cursor() as cur:
        lab.require_lab_warehouse(cur)
        before= headroom(cur)
        result={'observed_at_utc':datetime.now(timezone.utc).isoformat(),'kind':'Isolated 10M synthetic scale validation; SQL timings are separate from Power BI timings',
                'synthetic':True,'requested_rows':ROWS,'warehouse_size':'X-Small','warehouse_generation':'1','monitor_before':before,'checks':[]}
        try:
            cur.execute('USE ROLE SYSADMIN')
            cur.execute('USE WAREHOUSE RETAIL_LAB_WH')
            cur.execute('ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS=300')
            cur.execute('ALTER SESSION SET STATEMENT_QUEUED_TIMEOUT_IN_SECONDS=60')
            cur.execute("ALTER SESSION SET QUERY_TAG='retail_studio_scale_10m'")
            preserved=fingerprint(cur)
            if preserved[0]!=1_000_000:raise RuntimeError('The preserved ANALYTICS baseline is not the expected one-million-row source.')
            cur.execute('CREATE SCHEMA IF NOT EXISTS '+SCHEMA)
            cur.execute('USE SCHEMA '+SCHEMA)
            existing={x['name'] for x in records(cur,'SHOW TABLES IN SCHEMA '+SCHEMA)}
            if existing-EXPECTED:raise RuntimeError('Unexpected tables in the dedicated scale schema; refusing mutations.')
            started=time.perf_counter()
            for filename in ['02_dimensions.sql','03_detail.sql','04_optimize.sql']:
                for sql in lab.read_statements(filename,ROWS):
                    match=re.match(r'CREATE OR REPLACE TABLE ([A-Z_]+)',sql.lstrip() if not sql.startswith('--') else re.sub(r'(?m)^--.*\n?','',sql).lstrip())
                    if not match:raise RuntimeError('Unexpected scale DDL shape.')
                    table=match[1]
                    if table in existing:continue
                    headroom(cur)
                    print('Creating '+table,flush=True)
                    cur.execute(sql.replace('CREATE OR REPLACE TABLE','CREATE TABLE',1))
                    existing.add(table)
                if filename=='03_detail.sql':result['checks'].extend(validate(cur,'03_validate_baseline.sql'))
            result['checks'].extend(validate(cur,'05_validate.sql'))
            cur.execute('SELECT COUNT(*),COUNT(DISTINCT BASKET_ID),SUM(NET_SALES),SUM(COST_AMOUNT),SUM(QUANTITY),HASH_AGG(*) FROM FACT_SALES_BASELINE')
            count,baskets,net,cost,units,baseline_hash=cur.fetchone()
            cur.execute('SELECT HASH_AGG(*) FROM FACT_SALES')
            if cur.fetchone()[0]!=baseline_hash:raise RuntimeError('Ordered detail does not match the complete baseline row fingerprint.')
            result['checks'].append({'check':'Complete baseline and ordered-detail row fingerprints match','violations':0})
            cur.execute('SELECT COUNT(*) FROM AGG_SALES_DAILY');aggregate_rows=cur.fetchone()[0]
            result.update(actual_rows=count,baskets=baskets,net_sales=str(net),cost_amount=str(cost),units=units,aggregate_rows=aggregate_rows,
                          detail_to_aggregate_row_ratio=round(count/aggregate_rows,3),build_and_validation_client_seconds=round(time.perf_counter()-started,3))
            if benchmark:
                headroom(cur)
                print('Running matched warm SQL benchmark; persisted result reuse disabled.',flush=True)
                lab.benchmark(cur,reps,output/'raw-benchmark')
                summary=json.loads((output/'raw-benchmark/summary.json').read_text())
                summary.pop('warehouse',None)
                result['sql_benchmark']=summary
            if fingerprint(cur)!=preserved:raise RuntimeError('The original one-million-row source changed during the run.')
            result['preserved_one_million_source_unchanged']=True
            result['passed']=True
        finally:
            state=next(x for x in records(cur,"SHOW WAREHOUSES LIKE 'RETAIL_LAB_WH'") if x['name']=='RETAIL_LAB_WH')['state']
            if state=='STARTED':cur.execute('ALTER WAREHOUSE RETAIL_LAB_WH SUSPEND')
            for attempt in range(10):
                result['warehouse_suspended_at_end']=next(x for x in records(cur,"SHOW WAREHOUSES LIKE 'RETAIL_LAB_WH'") if x['name']=='RETAIL_LAB_WH')['state']=='SUSPENDED'
                if result['warehouse_suspended_at_end']:break
                time.sleep(.5)
            result['monitor_after']=monitor(cur)
            result['cost_note']='Monitor readings may lag; differences are not final billed workload costs. No quota, warehouse size, or serverless feature was changed.'
            (output/'scale-summary.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
        if not result['warehouse_suspended_at_end']:
            raise RuntimeError('Warehouse suspension was requested but not confirmed; inspect its state before continuing.')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--connection-name',default='retail_lab')
    p.add_argument('--prompt-password',action='store_true')
    p.add_argument('--prompt-mfa',action='store_true')
    p.add_argument('--benchmark',action='store_true')
    p.add_argument('--reps',type=int,choices=range(10,31),default=10)
    p.add_argument('--out',type=Path,default=lab.ROOT/'.local/scale-10m')
    a=p.parse_args()
    try:
        with lab.connect(a.connection_name,a.prompt_password,a.prompt_mfa) as conn:
            result=run(conn,a.out,a.reps,a.benchmark)
            print('Validated '+f'{result["actual_rows"]:,}'+' rows; original source preserved; warehouse suspended.')
    except Exception as exc:raise SystemExit(lab.safe_error(exc)) from None

if __name__=='__main__':main()
