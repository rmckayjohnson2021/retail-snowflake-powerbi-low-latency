"""Compare full daily rollups with Stream-driven maintenance on isolated 10M-row clones.

Each batch exercises corrections, moved groups, cancellations, and new sales.
Profiles and full-result reconciliation show how the alternatives behave."""
from __future__ import annotations
import argparse
from datetime import date,datetime,timezone
from decimal import Decimal
import json
import re
from pathlib import Path
import statistics
import time
import lab
import scale_studio
from ingestion_proof import suspend

SCHEMA='RETAIL_ANALYTICS_LAB.TUNING_STUDIO'
SOURCE='RETAIL_ANALYTICS_LAB.SCALE_10M'
KEYS=('SALE_DATE','STORE_KEY','DEPARTMENT_KEY')
MEASURES=('QUANTITY','LINE_COUNT','GROSS_SALES','DISCOUNT_AMOUNT','NET_SALES','COST_AMOUNT','PROMO_NET_SALES')
SQL_FILE=lab.ROOT/'sql/11_incremental_rollup.sql'
ROLLUP='SELECT '+','.join(KEYS)+','+','.join('SUM('+m+') AS '+m for m in MEASURES)+' FROM FACT_SALES_CDC GROUP BY '+','.join(KEYS)


def signed_rollup(events):
    """Small independent Decimal reference for old/new group movement tests."""
    groups={}
    for action,row in events:
        if action not in {'INSERT','DELETE'}:raise ValueError('Unexpected stream action')
        key=tuple(row[k] for k in KEYS)
        values=groups.setdefault(key,{m:Decimal(0) for m in MEASURES})
        sign=1 if action=='INSERT' else -1
        for measure in MEASURES:values[measure]+=sign*Decimal(str(row[measure]))
    return groups


def apply_delta(aggregate,delta):
    result={k:dict(v) for k,v in aggregate.items()}
    for key,change in delta.items():
        values={m:result.get(key,{}).get(m,Decimal(0))+change[m] for m in MEASURES}
        if values['LINE_COUNT']<0:raise ValueError('Negative group count')
        if values['LINE_COUNT']==0:
            if any(v!=0 for v in values.values()):raise ValueError('Nonzero empty group')
            result.pop(key,None)
        else:result[key]=values
    return result


def date_predicate(dates):
    values=sorted(set(dates))
    if not values:return 'FALSE'
    if any(type(value) is not date for value in values):raise ValueError('Expected native dates')
    return 'T.SALE_DATE IN ('+','.join("'"+value.isoformat()+"'::DATE" for value in values)+')'


def scalar(cur,sql):
    cur.execute(sql);return cur.fetchone()[0]


def original_state(cur):
    cur.execute('SELECT COUNT(*),SUM(NET_SALES),SUM(COST_AMOUNT),SUM(QUANTITY),HASH_AGG(*) FROM '+SOURCE+'.FACT_SALES')
    return tuple(cur.fetchone())


def gold_state(cur,table='AGG_INCREMENTAL'):
    if table not in {'AGG_INCREMENTAL','AGG_JOURNAL','AGG_DIRECT'}:raise ValueError('Unexpected aggregate table')
    cur.execute('SELECT COUNT(*),SUM(LINE_COUNT),SUM(NET_SALES),SUM(COST_AMOUNT),HASH_AGG(*) FROM '+table)
    return tuple(cur.fetchone())


def profile(cur,query_id):
    # Missing profiles are recorded as unavailable rather than as zero scan work.
    try:
        rows=scale_studio.records(cur,"SELECT OPERATOR_TYPE,OPERATOR_STATISTICS,OPERATOR_ATTRIBUTES FROM TABLE(GET_QUERY_OPERATOR_STATS('"+query_id+"'))")
        for row in rows:
            for key in ('operator_statistics','operator_attributes'):
                if isinstance(row[key],str):row[key]=json.loads(row[key])
        return dict(available=bool(rows),operators=rows)
    except Exception as exc:return dict(available=False,error=lab.safe_error(exc))


def mutate_source(cur,batch,journal=False):
    """One quantity correction, five moved items, five canceled, five inserted."""
    canceled=11+batch*10;template=canceled+5
    inserted=10_000_001+batch*5
    cur.execute('BEGIN')
    try:
        if journal:
            if scalar(cur,f'SELECT COUNT(*) FROM JOURNAL_BATCHES WHERE BATCH_NO={batch}'):
                cur.execute('COMMIT');return False
            cur.execute(f'''INSERT INTO SALES_CHANGE_JOURNAL
 SELECT LINE_ID,{batch},-1,'''+','.join(KEYS+MEASURES)+f''' FROM FACT_SALES_CDC
 WHERE LINE_ID=1 OR LINE_ID BETWEEN 6 AND 10 OR LINE_ID BETWEEN {canceled} AND {canceled+4}''')
        cur.execute('''UPDATE FACT_SALES_CDC F SET
 QUANTITY=F.QUANTITY+1,
 GROSS_SALES=((F.QUANTITY+1)*P.BASE_PRICE)::NUMBER(18,2),
 DISCOUNT_AMOUNT=IFF(F.PROMO_FLAG=1,ROUND((F.QUANTITY+1)*P.BASE_PRICE*.15,2),0),
 NET_SALES=((F.QUANTITY+1)*P.BASE_PRICE)-IFF(F.PROMO_FLAG=1,ROUND((F.QUANTITY+1)*P.BASE_PRICE*.15,2),0),
 COST_AMOUNT=ROUND((F.QUANTITY+1)*P.BASE_PRICE*P.COST_PERCENT/100,2),
 PROMO_NET_SALES=IFF(F.PROMO_FLAG=1,((F.QUANTITY+1)*P.BASE_PRICE)-ROUND((F.QUANTITY+1)*P.BASE_PRICE*.15,2),0)
 FROM '''+SOURCE+'''.DIM_PRODUCT P WHERE F.PRODUCT_KEY=P.PRODUCT_KEY AND F.LINE_ID=1''')
        cur.execute("UPDATE FACT_SALES_CDC SET SALE_DATE=DATEADD('day',IFF(SALE_DATE<'2026-12-31'::DATE,1,-1),SALE_DATE),STORE_KEY=MOD(STORE_KEY,120)+1 WHERE LINE_ID BETWEEN 6 AND 10")
        cur.execute(f'DELETE FROM FACT_SALES_CDC WHERE LINE_ID BETWEEN {canceled} AND {canceled+4}')
        cur.execute(f'''INSERT INTO FACT_SALES_CDC
 SELECT {inserted}+LINE_ID-{template},2000001+{batch},SALE_DATE,STORE_KEY,DEPARTMENT_KEY,
 PRODUCT_KEY,QUANTITY,PROMO_FLAG,LINE_COUNT,GROSS_SALES,DISCOUNT_AMOUNT,NET_SALES,COST_AMOUNT,PROMO_NET_SALES
 FROM FACT_SALES_CDC WHERE LINE_ID BETWEEN {template} AND {template+4}''')
        if journal:
            cur.execute(f'''INSERT INTO SALES_CHANGE_JOURNAL
 SELECT LINE_ID,{batch},1,'''+','.join(KEYS+MEASURES)+f''' FROM FACT_SALES_CDC
 WHERE LINE_ID=1 OR LINE_ID BETWEEN 6 AND 10 OR LINE_ID BETWEEN {inserted} AND {inserted+4}''')
            cur.execute(f'INSERT INTO JOURNAL_BATCHES VALUES ({batch},CURRENT_TIMESTAMP())')
        cur.execute('COMMIT')
        return True
    except BaseException:
        cur.execute('ROLLBACK');raise


def incremental(cur,rollback=False):
    statements=[part.strip() for part in SQL_FILE.read_text(encoding='utf-8-sig').split('-- @statement')]
    started=time.perf_counter();ids={}
    cur.execute('BEGIN')
    try:
        cur.execute(statements[0])
        cur.execute(statements[1]);ids['stream_grouping']=cur.sfqid
        cur.execute('SELECT DISTINCT SALE_DATE FROM DELTA_GROUPS ORDER BY SALE_DATE')
        dates=[r[0] for r in cur.fetchall()]
        invalid=' OR '.join('T.'+m+'+S.'+m+'<>0' for m in MEASURES)
        violations=scalar(cur,'''SELECT COUNT(*) FROM DELTA_GROUPS S LEFT JOIN AGG_INCREMENTAL T USING (SALE_DATE,STORE_KEY,DEPARTMENT_KEY)
 WHERE (T.SALE_DATE IS NULL AND S.LINE_COUNT<=0) OR (T.SALE_DATE IS NOT NULL AND
 (T.LINE_COUNT+S.LINE_COUNT<0 OR (T.LINE_COUNT+S.LINE_COUNT=0 AND ('''+invalid+'))))')
        if violations:raise RuntimeError('Delta would produce invalid aggregate state')
        cur.execute(statements[2].replace('{{DATE_PREDICATE}}',date_predicate(dates)))
        ids['aggregate_merge']=cur.sfqid;merge=cur.fetchall()
        cur.execute('ROLLBACK' if rollback else 'COMMIT')
    except BaseException:
        cur.execute('ROLLBACK');raise
    return dict(client_ms=round((time.perf_counter()-started)*1000,3),query_ids=ids,merge=merge,affected_dates=[d.isoformat() for d in dates],rolled_back=rollback)


def full_rebuild(cur):
    started=time.perf_counter()
    cur.execute('INSERT OVERWRITE INTO AGG_FULL_REBUILD '+ROLLUP)
    query_id=cur.sfqid;rows=cur.fetchall()
    return dict(client_ms=round((time.perf_counter()-started)*1000,3),query_ids=dict(full_rebuild=query_id),result=rows)


def reconcile(cur,table='AGG_INCREMENTAL',stream='FACT_CHANGES'):
    if table not in {'AGG_INCREMENTAL','AGG_JOURNAL','AGG_DIRECT'} or stream not in {'FACT_CHANGES','SALES_CHANGE_FEED','SALES_DIRECT_FEED'}:raise ValueError('Unexpected proof object')
    mismatches=scalar(cur,'''WITH A AS (SELECT * FROM '''+table+''' MINUS SELECT * FROM AGG_FULL_REBUILD),
 B AS (SELECT * FROM AGG_FULL_REBUILD MINUS SELECT * FROM '''+table+''')
 SELECT (SELECT COUNT(*) FROM A)+(SELECT COUNT(*) FROM B)''')
    if mismatches:raise RuntimeError('Incremental and full aggregates differ')
    cur.execute('SELECT COUNT(*),SUM(LINE_COUNT),SUM(NET_SALES),SUM(COST_AMOUNT) FROM '+table)
    groups,lines,net,cost=cur.fetchone()
    if lines!=10_000_000:raise RuntimeError('Unexpected fact line count')
    if scalar(cur,'SELECT COUNT(*) FROM '+stream)!=0:raise RuntimeError('Stream offset did not advance')
    return dict(differing_rows=mismatches,groups=groups,lines=lines,net_sales=str(net),cost_amount=str(cost),stream_rows_remaining=0)


def validate_model(cur,aggregate):
    if aggregate not in {'AGG_INCREMENTAL','AGG_JOURNAL','AGG_DIRECT'}:raise ValueError('Unexpected aggregate')
    checks=[]
    for sql in lab.read_statements('03_validate_baseline.sql',10_000_000):
        sql=sql.replace('FACT_SALES_BASELINE','FACT_SALES_CDC')
        for dimension in ('DIM_DATE','DIM_STORE','DIM_DEPARTMENT','DIM_PRODUCT'):
            sql=re.sub(r'\b'+dimension+r'\b',SOURCE+'.'+dimension,sql)
        cur.execute(sql)
        for name,violations in cur.fetchall():
            if violations!=0:raise RuntimeError('Mutated fact validation failed: '+name)
            checks.append(dict(check=name,violations=violations))
    duplicates=scalar(cur,'SELECT COUNT(*) FROM (SELECT '+','.join(KEYS)+' FROM '+aggregate+' GROUP BY '+','.join(KEYS)+' HAVING COUNT(*)<>1)')
    if duplicates:raise RuntimeError('Aggregate keys are not unique')
    checks.append(dict(check='Unique aggregate grain',violations=duplicates))
    return checks


def run(conn,output,repetitions=5):
    output.mkdir(parents=True,exist_ok=True)
    result=dict(started_at_utc=datetime.now(timezone.utc).isoformat(),kind='10M full rebuild versus Stream-driven rollup maintenance',synthetic=True,repetitions=repetitions,samples=[])
    with conn.cursor() as cur:
        lab.require_lab_warehouse(cur);result['monitor_before']=scale_studio.headroom(cur)
        try:
            cur.execute('USE ROLE SYSADMIN');cur.execute('USE WAREHOUSE RETAIL_LAB_WH')
            cur.execute('ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS=90')
            cur.execute('ALTER SESSION SET STATEMENT_QUEUED_TIMEOUT_IN_SECONDS=15')
            cur.execute('ALTER SESSION SET USE_CACHED_RESULT=FALSE')
            cur.execute("ALTER SESSION SET QUERY_TAG='retail_advanced_tuning_setup'")
            if scale_studio.records(cur,"SHOW SCHEMAS LIKE 'TUNING_STUDIO' IN DATABASE RETAIL_ANALYTICS_LAB"):
                raise RuntimeError('TUNING_STUDIO already exists; refusing to reset an existing experiment')
            preserved=original_state(cur)
            if preserved[0]!=10_000_000:raise RuntimeError('Expected the existing 10M source')
            cur.execute('CREATE SCHEMA '+SCHEMA);cur.execute('USE SCHEMA '+SCHEMA)
            for target,source in [('FACT_SALES_CDC','FACT_SALES'),('AGG_INCREMENTAL','AGG_SALES_DAILY'),('AGG_FULL_REBUILD','AGG_SALES_DAILY')]:
                cur.execute('CREATE TRANSIENT TABLE '+target+' CLONE '+SOURCE+'.'+source)
            cur.execute('CREATE TRANSIENT TABLE DELTA_GROUPS LIKE AGG_INCREMENTAL')
            cur.execute('CREATE STREAM FACT_CHANGES ON TABLE FACT_SALES_CDC APPEND_ONLY=FALSE SHOW_INITIAL_ROWS=FALSE')
            result['initial_aggregate']=gold_state(cur)
            for batch in range(repetitions+1):
                scale_studio.headroom(cur)
                cur.execute("ALTER SESSION SET QUERY_TAG='retail_advanced_tuning_batch_"+str(batch)+"'")
                mutate_source(cur,batch)
                cur.execute('SELECT METADATA$ACTION,METADATA$ISUPDATE,COUNT(*) FROM FACT_CHANGES GROUP BY 1,2 ORDER BY 1,2')
                changes=cur.fetchall()
                if sum(r[2] for r in changes)!=22:raise RuntimeError('Expected exactly 22 stream records')
                if batch==0:
                    before=gold_state(cur);probe=incremental(cur,rollback=True)
                    result['rollback_probe']=dict(aggregate_unchanged=gold_state(cur)==before,stream_rows_after=scalar(cur,'SELECT COUNT(*) FROM FACT_CHANGES'))
                    if not result['rollback_probe']['aggregate_unchanged'] or result['rollback_probe']['stream_rows_after']!=22:raise RuntimeError('Rollback did not preserve target and stream')
                sample=dict(batch=batch,warmup=batch==0,stream_changes=changes,stream_rows=22)
                order=('incremental','full') if batch%2==0 else ('full','incremental')
                sample['variant_order']=order
                for variant in order:sample[variant]=incremental(cur) if variant=='incremental' else full_rebuild(cur)
                sample['reconciliation']=reconcile(cur)
                # Collect after timing; profiles may be unavailable on an account.
                sample['profiles']={name:profile(cur,qid) for variant in ('full','incremental') for name,qid in sample[variant]['query_ids'].items()}
                result['samples'].append(sample)
                (output/'advanced-raw.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
                print('Batch '+str(batch)+': exact aggregates match; 22 CDC records consumed.',flush=True)
            before=gold_state(cur);retry=incremental(cur)
            result['empty_retry']=dict(aggregate_unchanged=gold_state(cur)==before,reconciliation=reconcile(cur),processing=retry)
            if not result['empty_retry']['aggregate_unchanged']:raise RuntimeError('Empty retry changed aggregate')
            result['final_data_checks']=validate_model(cur,'AGG_INCREMENTAL')
            if original_state(cur)!=preserved:raise RuntimeError('Original 10M source changed')
            result['original_source_unchanged']=True
            measured=[s for s in result['samples'] if not s['warmup']]
            result['timing_summary']={v:dict(client_median_ms=round(statistics.median(s[v]['client_ms'] for s in measured),3),client_min_ms=min(s[v]['client_ms'] for s in measured),client_max_ms=max(s[v]['client_ms'] for s in measured)) for v in ('full','incremental')}
            result['passed']=True
        finally:
            cur.execute('ROLLBACK')
            result['warehouse_state_at_end']=suspend(cur)
            result['monitor_after']=scale_studio.monitor(cur)
            result['finished_at_utc']=datetime.now(timezone.utc).isoformat()
            (output/'advanced-raw.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connection-name',default='retail_lab');parser.add_argument('--prompt-password',action='store_true')
    parser.add_argument('--out',type=Path,default=lab.ROOT/'.local/advanced-tuning')
    args=parser.parse_args()
    try:
        with lab.connect(args.connection_name,args.prompt_password) as connection:
            report=run(connection,args.out)
        print(json.dumps({k:report[k] for k in ['passed','timing_summary','warehouse_state_at_end','monitor_after']},indent=2))
    except Exception as exc:raise SystemExit(lab.safe_error(exc)) from None
