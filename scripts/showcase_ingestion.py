"""Load a million external sales lines and maintain a monthly summary atomically."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import time

import lab
import showcase_100m as showcase
from scale_studio import records

ROWS = 1_000_000
HEADERS = ('LINE_ID','BASKET_ID','SALE_DATE','STORE_KEY','DEPARTMENT_KEY','PRODUCT_KEY',
           'QUANTITY','PROMO_FLAG','LINE_COUNT','GROSS_SALES','DISCOUNT_AMOUNT','NET_SALES','COST_AMOUNT','PROMO_NET_SALES')


def money(value):
    return value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)


def generate(prices, destination):
    """The CSV is produced outside Snowflake, using its small product price list."""
    totals = {k: Decimal(0) for k in showcase.METRICS}
    with destination.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream); writer.writerow(HEADERS)
        for offset in range(ROWS):
            line = 100_000_001+offset
            basket = (line-1)//5+1
            store = ((basket-20_000_001)*37)%120+1
            product = (offset*7919)%12000+1
            department, price, cost_percent = prices[product]
            quantity = 1+(offset*7)%4
            promo = int(offset%10 < 3)
            gross = money(price*quantity)
            discount = money(gross*Decimal('.15')) if promo else Decimal('0.00')
            net = gross-discount
            cost = money(gross*cost_percent/100)
            promo_net = net if promo else Decimal('0.00')
            row = (line,basket,'2026-12-30',store,department,product,quantity,promo,1,gross,discount,net,cost,promo_net)
            writer.writerow(row)
            values = dict(zip(HEADERS,row)); values['BASKETS'] = int((line-1)%5 == 0)
            for key in totals: totals[key] += values[key]
    with destination.open('rb') as stream:
        digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(rows=ROWS, bytes=destination.stat().st_size,
                sha256=digest,
                totals={k:str(v) for k,v in totals.items()})


def timed(cur, sql):
    start = time.perf_counter(); cur.execute(sql); fetched = cur.fetchall()
    return dict(client_ms=round((time.perf_counter()-start)*1000,3),query_id=cur.sfqid),fetched


def state(cur):
    cur.execute('SELECT COUNT(*),HASH_AGG(*) FROM FACT_SALES_CURRENT'); detail = list(cur.fetchone())
    cur.execute('SELECT COUNT(*),HASH_AGG(*) FROM STORE_MONTHLY_CURRENT'); summary = list(cur.fetchone())
    return dict(detail=detail, summary=summary)


def run(conn, out):
    out.mkdir(parents=True, exist_ok=True)
    result = dict(observed_at_utc=datetime.now(timezone.utc).isoformat(),synthetic=True,
                  kind='Actual external CSV ingestion into the isolated 100M-row current model')
    with conn.cursor() as cur:
        try:
            result['monitor_before'] = showcase.prepare(cur)
            cur.execute('USE SCHEMA '+showcase.SCHEMA)
            cur.execute('SELECT PRODUCT_KEY,DEPARTMENT_KEY,BASE_PRICE,COST_PERCENT FROM DIM_PRODUCT')
            prices = {int(p):(int(d),Decimal(price),Decimal(cost)) for p,d,price,cost in cur.fetchall()}
            path = (out/'batch_001.csv').resolve()
            manifest = out/'batch_001-manifest.json'
            if not path.exists():
                data = generate(prices,path); manifest.write_text(json.dumps(data,indent=2))
            else:
                data=json.loads(manifest.read_text())
                with path.open('rb') as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=data['sha256']:
                        raise RuntimeError('External batch differs from its manifest.')
            result['external_batch']=data
            cur.execute('CREATE TABLE IF NOT EXISTS FACT_SALES_CURRENT CLONE FACT_SALES_ORDERED')
            cur.execute('CREATE TABLE IF NOT EXISTS STORE_MONTHLY_CURRENT CLONE STORE_MONTHLY')
            cur.execute('CREATE TABLE IF NOT EXISTS SALES_BATCH LIKE FACT_SALES_BASELINE')
            cur.execute('CREATE TABLE IF NOT EXISTS DELIVERY_LEDGER(BATCH_NO NUMBER,CONTENT_SHA256 VARCHAR,ROWS_APPLIED NUMBER,APPLIED_AT TIMESTAMP_LTZ)')
            cur.execute("CREATE FILE FORMAT IF NOT EXISTS CSV_BATCH TYPE=CSV SKIP_HEADER=1 FIELD_OPTIONALLY_ENCLOSED_BY='\"' ERROR_ON_COLUMN_COUNT_MISMATCH=TRUE")
            cur.execute('CREATE STAGE IF NOT EXISTS EXTERNAL_BATCHES FILE_FORMAT=CSV_BATCH')
            cur.execute('SELECT COUNT(*) FROM DELIVERY_LEDGER')
            if cur.fetchone()[0]:
                raise RuntimeError('This initial delivery already ran. Retained objects are not reset.')
            local_uri = str(path).replace('\\','/').replace("'","''")
            result['upload'],_ = timed(cur,"PUT 'file://"+local_uri+"' @EXTERNAL_BATCHES AUTO_COMPRESS=TRUE OVERWRITE=FALSE")
            copy_sql = "COPY INTO SALES_BATCH FROM @EXTERNAL_BATCHES FILES=('batch_001.csv.gz') FILE_FORMAT=(FORMAT_NAME='CSV_BATCH') ON_ERROR=ABORT_STATEMENT FORCE=FALSE"
            result['copy'], copy_rows = timed(cur,copy_sql)
            result['copy']['rows_loaded']=sum(int(row[3]) for row in copy_rows if len(row)>3 and row[3] is not None)
            cur.execute('SELECT COUNT(*),COUNT(DISTINCT LINE_ID),MIN(LINE_ID),MAX(LINE_ID),COUNT(DISTINCT STORE_KEY) FROM SALES_BATCH')
            row = cur.fetchone()
            if tuple(row)!=(ROWS,ROWS,100_000_001,101_000_000,120):
                raise RuntimeError('External landing counts, IDs, or stores disagree.')
            loaded = showcase.totals(cur,'(SELECT '+showcase.DETAIL_COLUMNS+' FROM SALES_BATCH)')
            for metric in showcase.METRICS:
                if Decimal(loaded[metric]) != Decimal(data['totals'][metric]):
                    raise RuntimeError('CSV/landing financial reconciliation failed: '+metric)
            result['landing_reconciled']=True
            result['before']=showcase.totals(cur,'(SELECT '+showcase.DETAIL_COLUMNS+' FROM FACT_SALES_CURRENT)')
            assignments = ','.join(f'T.{m}=T.{m}+S.{m}' for m in showcase.METRICS)
            columns = 'SALE_DATE,STORE_KEY,'+','.join(showcase.METRICS)
            source = f"SELECT DATE_TRUNC('MONTH',F.SALE_DATE)::DATE AS SALE_DATE,F.STORE_KEY,{showcase.SUMS} FROM (SELECT {showcase.DETAIL_COLUMNS} FROM SALES_BATCH) F GROUP BY 1,2"
            merge = f'''MERGE INTO STORE_MONTHLY_CURRENT T USING ({source}) S
                ON T.SALE_DATE=S.SALE_DATE AND T.STORE_KEY=S.STORE_KEY
                WHEN MATCHED THEN UPDATE SET {assignments}
                WHEN NOT MATCHED THEN INSERT ({columns}) VALUES ({','.join('S.'+c for c in columns.split(','))})'''
            # One writer owns this demonstration. Landing data is immutable;
            # detail, summary, and delivery ledger commit together.
            cur.execute('BEGIN')
            try:
                result['insert_detail'],_ = timed(cur,'INSERT INTO FACT_SALES_CURRENT SELECT * FROM SALES_BATCH')
                result['incremental_summary'],changed = timed(cur,merge)
                result['incremental_summary']['merge_result']=[list(x) for x in changed]
                cur.execute('INSERT INTO DELIVERY_LEDGER VALUES(1,%s,%s,CURRENT_TIMESTAMP())',(data['sha256'],ROWS))
                cur.execute('COMMIT')
            except Exception:
                cur.execute('ROLLBACK'); raise
            cur.execute('SELECT COUNT(*) FROM ('+source+')'); result['affected_month_store_groups']=int(cur.fetchone()[0])
            full = f"SELECT DATE_TRUNC('MONTH',F.SALE_DATE)::DATE AS SALE_DATE,F.STORE_KEY,{showcase.SUMS} FROM (SELECT {showcase.DETAIL_COLUMNS} FROM FACT_SALES_CURRENT) F GROUP BY 1,2"
            result['full_rebuild'],_ = timed(cur,'CREATE TEMP TABLE REBUILT_MONTHLY AS '+full)
            cur.execute('SELECT COUNT(*) FROM ((SELECT * FROM STORE_MONTHLY_CURRENT MINUS SELECT * FROM REBUILT_MONTHLY) UNION ALL (SELECT * FROM REBUILT_MONTHLY MINUS SELECT * FROM STORE_MONTHLY_CURRENT))')
            if cur.fetchone()[0] != 0:
                raise RuntimeError('Incremental summary differs from the complete 101M-row recomputation.')
            result['all_summary_rows_reconciled']=True
            result['after']=showcase.totals(cur,'(SELECT '+showcase.DETAIL_COLUMNS+' FROM FACT_SALES_CURRENT)')
            if result['after']['rows'] != 101_000_000:
                raise RuntimeError('Current source does not contain 101M physical rows.')
            for metric in showcase.METRICS:
                if Decimal(result['after'][metric])-Decimal(result['before'][metric]) != Decimal(data['totals'][metric]):
                    raise RuntimeError('Initial source plus delivery differs from current: '+metric)
            before_replay = state(cur)
            result['replay_copy'], replay = timed(cur,copy_sql)
            result['replay_copy']['rows_loaded']=sum(int(row[3]) for row in replay if len(row)>3 and row[3] is not None)
            cur.execute('SELECT CONTENT_SHA256,ROWS_APPLIED FROM DELIVERY_LEDGER WHERE BATCH_NO=1')
            ledger = cur.fetchall()
            if ledger != [(data['sha256'],ROWS)]:
                raise RuntimeError('Delivery ledger does not uniquely identify the applied batch.')
            result['replay_skipped_by_ledger']=True
            if state(cur) != before_replay:
                raise RuntimeError('Repeat delivery changed the current model.')
            result['replay_complete_fingerprints_unchanged']=True
            cur.execute('CREATE OR REPLACE VIEW REPORT_CURRENT_MONTHLY AS SELECT * FROM STORE_MONTHLY_CURRENT')
            cur.execute('CREATE OR REPLACE VIEW REPORT_CURRENT_DETAIL AS SELECT '+showcase.DETAIL_COLUMNS+' FROM FACT_SALES_CURRENT')
            for name in ('REPORT_CURRENT_MONTHLY','REPORT_CURRENT_DETAIL'):
                cur.execute('GRANT SELECT ON VIEW '+name+' TO ROLE RETAIL_LAB_REPORTER')
            result['passed']=True
        finally:
            result['restored']=showcase.finish(cur)
            (out/'ingestion-summary.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connection-name',default='retail_lab')
    parser.add_argument('--prompt-password',action='store_true')
    parser.add_argument('--out',type=Path,default=lab.ROOT/'.local/showcase-100m')
    args=parser.parse_args()
    try:
        with lab.connect(args.connection_name,args.prompt_password) as connection:
            run(connection,args.out)
    except Exception as exc:
        raise SystemExit(lab.safe_error(exc)) from None
