"""Matched full/procedure/single-MERGE comparison on the same journal batches.

Requires the completed journal experiment. Each consumer owns an independent
stream offset. Input and reconciliation checks are outside every timed variant;
the direct variant includes its affected-date lookup and atomic MERGE.
The benchmark serializes source writes and both consumers and explicitly opts
into serialized_batch mode. The reusable consumer defaults to one transaction
around the lookup and MERGE so concurrent writers cannot invalidate the date set.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import statistics
import time
import lab,scale_studio
import advanced_tuning as tuning
import journal_tuning
from ingestion_proof import suspend


def merge_sql(dates):
    merge=tuning.SQL_FILE.read_text(encoding='utf-8-sig').split('-- @statement')[2].strip()
    merge='\n'.join(line for line in merge.splitlines() if not line.lstrip().startswith('--'))
    grouped='SELECT '+','.join(tuning.KEYS)+','+','.join('SUM(CHANGE_SIGN*'+m+') AS '+m for m in tuning.MEASURES)+' FROM SALES_DIRECT_FEED GROUP BY '+','.join(tuning.KEYS)
    return merge.replace('AGG_INCREMENTAL','AGG_DIRECT').replace('USING DELTA_GROUPS S','USING ('+grouped+') S').replace('{{DATE_PREDICATE}}',tuning.date_predicate(dates))


def apply_direct(cur,rollback=False,serialized_batch=False):
    started=time.perf_counter()
    transaction=rollback or not serialized_batch
    if transaction:cur.execute('BEGIN')
    try:
        cur.execute('SELECT DISTINCT SALE_DATE FROM SALES_DIRECT_FEED ORDER BY SALE_DATE')
        dates=[r[0] for r in cur.fetchall()]
        cur.execute(merge_sql(dates));query_id=cur.sfqid;rows=cur.fetchall()
        if transaction:cur.execute('ROLLBACK' if rollback else 'COMMIT')
    except BaseException:
        cur.execute('ROLLBACK');raise
    return dict(client_ms=round((time.perf_counter()-started)*1000,3),query_id=query_id,merge=rows,affected_dates=[d.isoformat() for d in dates],rolled_back=rollback,consistency_mode='serialized_batch' if serialized_batch and not rollback else 'transaction_snapshot')


def run(conn,output,repetitions=5):
    output.mkdir(parents=True,exist_ok=True)
    result=dict(started_at_utc=datetime.now(timezone.utc).isoformat(),kind='Matched full versus journal procedure versus single atomic MERGE',synthetic=True,repetitions=repetitions,samples=[])
    with conn.cursor() as cur:
        lab.require_lab_warehouse(cur);result['monitor_before']=scale_studio.headroom(cur)
        try:
            cur.execute('USE ROLE SYSADMIN');cur.execute('USE WAREHOUSE RETAIL_LAB_WH')
            cur.execute('USE SCHEMA '+journal_tuning.SCHEMA)
            cur.execute('ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS=90')
            cur.execute('ALTER SESSION SET STATEMENT_QUEUED_TIMEOUT_IN_SECONDS=15')
            cur.execute('ALTER SESSION SET USE_CACHED_RESULT=FALSE')
            cur.execute("ALTER SESSION SET QUERY_TAG='retail_direct_tuning_setup'")
            if str(scale_studio.records(cur,"SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION")[0]['value']).lower()!='true':raise RuntimeError('Direct DML requires autocommit enabled')
            if scale_studio.records(cur,"SHOW TABLES LIKE 'AGG_DIRECT'"):raise RuntimeError('AGG_DIRECT already exists; existing experiment will not be reset')
            if tuning.scalar(cur,'SELECT COUNT(*) FROM SALES_CHANGE_FEED')!=0:raise RuntimeError('Finish journal experiment before starting direct comparison')
            before=tuning.reconcile(cur,'AGG_JOURNAL','SALES_CHANGE_FEED')
            if before['lines']!=10_000_000:raise RuntimeError('Expected the 10M journal state')
            first_batch=int(tuning.scalar(cur,'SELECT MAX(BATCH_NO)+1 FROM JOURNAL_BATCHES'))
            if first_batch!=6:raise RuntimeError('Expected six completed journal batches')
            preserved=tuning.original_state(cur)
            cur.execute('CREATE TRANSIENT TABLE AGG_DIRECT CLONE AGG_JOURNAL')
            cur.execute('CREATE STREAM SALES_DIRECT_FEED ON TABLE SALES_CHANGE_JOURNAL APPEND_ONLY=TRUE SHOW_INITIAL_ROWS=FALSE')
            variants=('full','procedure','direct')
            for index in range(repetitions+1):
                scale_studio.headroom(cur);batch=first_batch+index
                cur.execute("ALTER SESSION SET QUERY_TAG='retail_direct_tuning_batch_"+str(batch)+"'")
                if not tuning.mutate_source(cur,batch,journal=True):raise RuntimeError('Unexpected duplicate source batch')
                for stream in ('SALES_CHANGE_FEED','SALES_DIRECT_FEED'):
                    if tuning.scalar(cur,'SELECT COUNT(*) FROM '+stream)!=22:raise RuntimeError('Each consumer must see the same 22 journal rows')
                if index==0:
                    old=tuning.gold_state(cur,'AGG_DIRECT');apply_direct(cur,True)
                    result['rollback_probe']=dict(aggregate_unchanged=old==tuning.gold_state(cur,'AGG_DIRECT'),stream_rows_after=tuning.scalar(cur,'SELECT COUNT(*) FROM SALES_DIRECT_FEED'))
                    if not result['rollback_probe']['aggregate_unchanged'] or result['rollback_probe']['stream_rows_after']!=22:raise RuntimeError('Direct rollback lost pending changes')
                order=variants[index%3:]+variants[:index%3]
                sample=dict(batch=batch,warmup=index==0,stream_rows_per_consumer=22,variant_order=order)
                for variant in order:
                    sample[variant]=tuning.full_rebuild(cur) if variant=='full' else journal_tuning.apply_journal(cur) if variant=='procedure' else apply_direct(cur,serialized_batch=True)
                sample['direct_reconciliation']=tuning.reconcile(cur,'AGG_DIRECT','SALES_DIRECT_FEED')
                sample['procedure_reconciliation']=tuning.reconcile(cur,'AGG_JOURNAL','SALES_CHANGE_FEED')
                ids=dict(sample['full']['query_ids'])
                ids['direct_merge']=sample['direct']['query_id']
                ids['procedure_grouping']=sample['procedure']['procedure_result']['stage_query_id']
                ids['procedure_merge']=sample['procedure']['procedure_result']['merge_query_id']
                sample['profiles']={name:tuning.profile(cur,qid) for name,qid in ids.items()}
                result['samples'].append(sample)
                (output/'direct-raw.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
                print('Matched batch '+str(batch)+': all three aggregates match; independent offsets consumed.',flush=True)
            old=tuning.gold_state(cur,'AGG_DIRECT')
            skipped=not tuning.mutate_source(cur,first_batch+repetitions,journal=True)
            noop=apply_direct(cur,serialized_batch=True)
            result['duplicate_and_empty_retry']=dict(source_batch_skipped=skipped,aggregate_unchanged=old==tuning.gold_state(cur,'AGG_DIRECT'),processing=noop)
            if not skipped or not result['duplicate_and_empty_retry']['aggregate_unchanged']:raise RuntimeError('Direct retry changed state')
            result['final_data_checks']=tuning.validate_model(cur,'AGG_DIRECT')
            result['final_reconciliation']=tuning.reconcile(cur,'AGG_DIRECT','SALES_DIRECT_FEED')
            if tuning.original_state(cur)!=preserved:raise RuntimeError('Original source changed')
            result['original_source_unchanged']=True
            measured=[s for s in result['samples'] if not s['warmup']]
            result['timing_summary']={v:dict(client_median_ms=round(statistics.median(s[v]['client_ms'] for s in measured),3),client_min_ms=min(s[v]['client_ms'] for s in measured),client_max_ms=max(s[v]['client_ms'] for s in measured)) for v in variants}
            result['passed']=True
        finally:
            cur.execute('ROLLBACK');result['warehouse_state_at_end']=suspend(cur)
            result['monitor_after']=scale_studio.monitor(cur)
            result['finished_at_utc']=datetime.now(timezone.utc).isoformat()
            (output/'direct-raw.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connection-name',default='retail_lab');parser.add_argument('--prompt-password',action='store_true')
    parser.add_argument('--out',type=Path,default=lab.ROOT/'.local/direct-tuning')
    args=parser.parse_args()
    try:
        with lab.connect(args.connection_name,args.prompt_password) as connection:report=run(connection,args.out)
        print(json.dumps({k:report[k] for k in ['passed','timing_summary','warehouse_state_at_end','monitor_after']},indent=2))
    except Exception as exc:raise SystemExit(lab.safe_error(exc)) from None
