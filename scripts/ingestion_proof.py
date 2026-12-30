"""Load small sales CSV deliveries, merge versioned changes, and reconcile the resulting state."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import time
import lab
import scale_studio

SCHEMA = 'RETAIL_ANALYTICS_LAB.INGESTION_PROOF'
FIELDS = ['LINE_ID','SALE_DATE','STORE_KEY','PRODUCT_KEY','QUANTITY','NET_SALES','COST_AMOUNT','SOURCE_VERSION','OP','EVENT_UTC']
OUT = lab.ROOT / '.local/ingestion-proof'


def event(key, version=1, op='U', net=None, qty=None):
    amount=Decimal(10+key) if net is None else Decimal(str(net))
    return dict(zip(FIELDS,[key,'2026-12-01' if key<=50 else '2026-12-30',
        (key-1)%4+1,(key-1)%12+1,0 if op=='D' else (key%3+1 if qty is None else qty),
        '0.00' if op=='D' else f'{amount:.2f}','0.00' if op=='D' else f'{amount*Decimal(".6"):.2f}',
        version,op,'2026-12-30T10:00:00' if version==1 else '2026-12-30T20:00:00']))


def deliveries():
    return {'baseline':[event(i) for i in range(1,101)],
            'delta':[event(51,2,net=161,qty=1),event(52,2,op='D'),event(101,net=150,qty=3),event(102,net=75,qty=1)]}


def apply_events(state, events):
    """Independent expected state: retain tombstone versions against stale replay."""
    result=dict(state)
    for row in events:
        key=int(row['LINE_ID'])
        if key not in result or int(row['SOURCE_VERSION'])>int(result[key]['SOURCE_VERSION']):
            result[key]=dict(row)
        elif int(row['SOURCE_VERSION'])==int(result[key]['SOURCE_VERSION']) and row!=result[key]:
            raise ValueError('Conflicting payload for the same source version')
    return result


def expected(phase):
    batches=deliveries();state=apply_events({},batches['baseline'])
    if phase!='baseline':state=apply_events(state,batches['delta'])
    rows=[r for r in state.values() if r['OP']!='D']
    return dict(active_rows=len(rows),physical_rows=len(state),net_sales=str(sum(Decimal(r['NET_SALES']) for r in rows)),
                cost_amount=str(sum(Decimal(r['COST_AMOUNT']) for r in rows)),units=sum(int(r['QUANTITY']) for r in rows),
                history_rows=sum(r['SALE_DATE']<'2026-12-30' for r in rows))


def write_files(output=OUT):
    output.mkdir(parents=True,exist_ok=True);manifest={}
    for name,events in deliveries().items():
        path=output/(name+'.csv')
        with path.open('w',newline='',encoding='utf-8') as stream:
            writer=csv.DictWriter(stream,fieldnames=FIELDS);writer.writeheader();writer.writerows(events)
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        unique=output/(name+'-'+sha[:12]+'.csv')
        unique.write_bytes(path.read_bytes())
        manifest[name]=dict(file=unique.name,rows=len(events),bytes=unique.stat().st_size,sha256=sha)
    (output/'file-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def snapshot(cur):
    cur.execute("SELECT COUNT(*),SUM(NET_SALES),SUM(COST_AMOUNT),SUM(QUANTITY) FROM V_SALES_CURRENT")
    count,net,cost,units=cur.fetchone()
    cur.execute("SELECT COUNT(*),HASH_AGG(*) FROM FACT_SALES_STATE")
    physical,fingerprint=cur.fetchone()
    cur.execute("SELECT COUNT(*),HASH_AGG(*) FROM FACT_SALES_STATE WHERE SALE_DATE<'2026-12-30'::DATE")
    history,history_hash=cur.fetchone()
    return dict(active_rows=count,physical_rows=physical,net_sales=str(net),cost_amount=str(cost),units=units,
                history_rows=history,state_fingerprint=str(fingerprint),history_fingerprint=str(history_hash))


def suspend(cur):
    current=scale_studio.records(cur,"SHOW WAREHOUSES LIKE 'RETAIL_LAB_WH'")[0]['state']
    if current=='STARTED':cur.execute('ALTER WAREHOUSE RETAIL_LAB_WH SUSPEND')
    for _ in range(10):
        state=scale_studio.records(cur,"SHOW WAREHOUSES LIKE 'RETAIL_LAB_WH'")[0]['state']
        if state=='SUSPENDED':return state
        time.sleep(.5)
    return state


def run(conn,phase,output=OUT):
    manifest=write_files(output)
    report=dict(phase=phase,started_at_utc=datetime.now(timezone.utc).isoformat(),synthetic=True,
                namespace=SCHEMA,files=manifest,expected=expected(phase))
    with conn.cursor() as cur:
        lab.require_lab_warehouse(cur)
        report['monitor_before']=scale_studio.headroom(cur)
        try:
            cur.execute('USE ROLE SYSADMIN')
            cur.execute('USE WAREHOUSE RETAIL_LAB_WH')
            cur.execute('ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS=60')
            cur.execute('ALTER SESSION SET STATEMENT_QUEUED_TIMEOUT_IN_SECONDS=15')
            cur.execute("ALTER SESSION SET QUERY_TAG='retail_ingestion_proof_"+phase+"'")
            cur.execute('CREATE SCHEMA IF NOT EXISTS '+SCHEMA)
            cur.execute('USE SCHEMA '+SCHEMA)
            existing={r['name'] for r in scale_studio.records(cur,'SHOW TABLES IN SCHEMA '+SCHEMA)}
            if existing-{'RAW_SALES_EVENTS','FACT_SALES_STATE'}:raise RuntimeError('Unexpected objects in the proof schema')
            cur.execute("""CREATE FILE FORMAT IF NOT EXISTS SALES_CSV TYPE=CSV SKIP_HEADER=1 FIELD_OPTIONALLY_ENCLOSED_BY='"' EMPTY_FIELD_AS_NULL=FALSE""")
            cur.execute("CREATE STAGE IF NOT EXISTS SALES_STAGE FILE_FORMAT=(FORMAT_NAME='SALES_CSV')")
            columns='LINE_ID NUMBER(18,0), SALE_DATE DATE, STORE_KEY NUMBER(10,0), PRODUCT_KEY NUMBER(10,0), QUANTITY NUMBER(10,0), NET_SALES NUMBER(18,2), COST_AMOUNT NUMBER(18,2), SOURCE_VERSION NUMBER(10,0), OP VARCHAR(1), EVENT_UTC TIMESTAMP_NTZ'
            cur.execute('CREATE TABLE IF NOT EXISTS RAW_SALES_EVENTS ('+columns+', DELIVERY_FILE VARCHAR, LOADED_AT TIMESTAMP_NTZ)')
            cur.execute('CREATE TABLE IF NOT EXISTS FACT_SALES_STATE ('+columns+', INGESTED_AT TIMESTAMP_NTZ)')
            cur.execute('CREATE VIEW IF NOT EXISTS V_SALES_CURRENT AS SELECT LINE_ID,SALE_DATE,STORE_KEY,PRODUCT_KEY,QUANTITY,NET_SALES,COST_AMOUNT,SOURCE_VERSION,INGESTED_AT FROM FACT_SALES_STATE WHERE OP=\'U\'')
            cur.execute('GRANT USAGE ON SCHEMA '+SCHEMA+' TO ROLE RETAIL_LAB_REPORTER')
            cur.execute('GRANT SELECT ON VIEW V_SALES_CURRENT TO ROLE RETAIL_LAB_REPORTER')
            before=snapshot(cur)
            if phase=='baseline' and before['physical_rows']:
                if before['active_rows']!=100:raise RuntimeError('Proof already advanced; refusing to reset data')
            if phase in {'delta','replay'} and before['physical_rows'] not in {100,102}:raise RuntimeError('Run baseline before incremental delivery')
            batch='baseline' if phase=='baseline' else 'delta'
            path=output/manifest[batch]['file']
            started=time.perf_counter()
            cur.execute("PUT '"+path.resolve().as_uri().replace("'","''")+"' @SALES_STAGE AUTO_COMPRESS=TRUE OVERWRITE=FALSE")
            report['put']=cur.fetchall()
            filename=path.name+'.gz'
            cur.execute("""COPY INTO RAW_SALES_EVENTS FROM
 (SELECT $1::NUMBER,$2::DATE,$3::NUMBER,$4::NUMBER,$5::NUMBER,$6::NUMBER(18,2),$7::NUMBER(18,2),$8::NUMBER,$9::VARCHAR,$10::TIMESTAMP_NTZ,METADATA$FILENAME,CONVERT_TIMEZONE('UTC',CURRENT_TIMESTAMP())::TIMESTAMP_NTZ
 FROM @SALES_STAGE) FILES=('"""+filename+"') FILE_FORMAT=(FORMAT_NAME='SALES_CSV') FORCE=TRUE ON_ERROR='ABORT_STATEMENT'")
            report['copy']=cur.fetchall()
            cur.execute("SELECT COUNT(*) FROM (SELECT LINE_ID,SOURCE_VERSION FROM RAW_SALES_EVENTS GROUP BY LINE_ID,SOURCE_VERSION HAVING COUNT(DISTINCT HASH(SALE_DATE,STORE_KEY,PRODUCT_KEY,QUANTITY,NET_SALES,COST_AMOUNT,OP,EVENT_UTC))>1)")
            if cur.fetchone()[0]:raise RuntimeError('Conflicting same-version events; merge refused')
            cur.execute("""MERGE INTO FACT_SALES_STATE T USING
 (SELECT * FROM RAW_SALES_EVENTS QUALIFY ROW_NUMBER() OVER(PARTITION BY LINE_ID ORDER BY SOURCE_VERSION DESC,LOADED_AT DESC)=1) S
 ON T.LINE_ID=S.LINE_ID
 WHEN MATCHED AND S.SOURCE_VERSION>T.SOURCE_VERSION THEN UPDATE SET
 SALE_DATE=S.SALE_DATE,STORE_KEY=S.STORE_KEY,PRODUCT_KEY=S.PRODUCT_KEY,QUANTITY=S.QUANTITY,NET_SALES=S.NET_SALES,COST_AMOUNT=S.COST_AMOUNT,SOURCE_VERSION=S.SOURCE_VERSION,OP=S.OP,EVENT_UTC=S.EVENT_UTC,INGESTED_AT=S.LOADED_AT
 WHEN NOT MATCHED THEN INSERT (LINE_ID,SALE_DATE,STORE_KEY,PRODUCT_KEY,QUANTITY,NET_SALES,COST_AMOUNT,SOURCE_VERSION,OP,EVENT_UTC,INGESTED_AT)
 VALUES (S.LINE_ID,S.SALE_DATE,S.STORE_KEY,S.PRODUCT_KEY,S.QUANTITY,S.NET_SALES,S.COST_AMOUNT,S.SOURCE_VERSION,S.OP,S.EVENT_UTC,S.LOADED_AT)""")
            report['merge']=cur.fetchall()
            actual=snapshot(cur)
            for key,value in expected(phase).items():
                if key in {'net_sales','cost_amount'}:
                    if Decimal(actual[key])!=Decimal(value):raise RuntimeError('Financial reconciliation failed: '+key)
                elif actual[key]!=value:raise RuntimeError('Source reconciliation failed: '+key)
            if phase!='baseline' and actual['history_fingerprint']!=before['history_fingerprint']:raise RuntimeError('Historical source rows changed')
            if phase=='replay' and actual['state_fingerprint']!=before['state_fingerprint']:raise RuntimeError('Replay changed target state')
            report.update(before=before,actual=actual,copy_merge_validation_client_seconds=round(time.perf_counter()-started,3),passed=True)
        finally:
            report['warehouse_state_at_end']=suspend(cur)
            report['monitor_after']=scale_studio.monitor(cur)
            report['finished_at_utc']=datetime.now(timezone.utc).isoformat()
            (output/(phase+'-raw.json')).write_text(json.dumps(report,indent=2,default=str)+'\n')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['files','baseline','delta','replay'])
    parser.add_argument('--connection-name',default='retail_lab')
    parser.add_argument('--prompt-password',action='store_true')
    parser.add_argument('--out',type=Path,default=OUT)
    args=parser.parse_args()
    if args.phase=='files':
        print(json.dumps(write_files(args.out),indent=2));return
    try:
        with lab.connect(args.connection_name,args.prompt_password) as conn:
            result=run(conn,args.phase,args.out)
        print(json.dumps({k:result[k] for k in ['phase','actual','passed','warehouse_state_at_end','monitor_after']},indent=2))
    except Exception as exc:raise SystemExit(lab.safe_error(exc)) from None


if __name__=='__main__':main()
