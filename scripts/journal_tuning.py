"""Maintain retail rollups from an append-only change journal in a Snowflake procedure.

Fact updates and signed before/after images commit together. The serialized
writer records completed batches so duplicate delivery leaves the state intact."""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import statistics
import time
import lab,scale_studio
import advanced_tuning as tuning
from ingestion_proof import suspend

SCHEMA='RETAIL_ANALYTICS_LAB.TUNING_JOURNAL'


def procedure_sql():
    template=tuning.SQL_FILE.read_text(encoding='utf-8-sig').split('-- @statement')[2].strip()
    merge=template.replace('AGG_INCREMENTAL','AGG_JOURNAL').replace('DELTA_GROUPS','DELTA_JOURNAL')
    merge=merge.replace('{{DATE_PREDICATE}}','T.SALE_DATE IN ({{DATES}})')
    invalid=' OR '.join('T.'+m+'+S.'+m+'<>0' for m in tuning.MEASURES)
    signed=','.join('SUM(CHANGE_SIGN*'+m+') AS '+m for m in tuning.MEASURES)
    return '''CREATE PROCEDURE APPLY_JOURNAL_ROLLUP(ROLLBACK_DRILL BOOLEAN)
RETURNS VARIANT LANGUAGE SQL EXECUTE AS CALLER AS $$
DECLARE
 date_literals VARCHAR;
 merge_statement VARCHAR;
 stage_query VARCHAR;
 merge_query VARCHAR;
 group_count INTEGER;
 violation_count INTEGER;
 merged_rows INTEGER;
 invalid_delta EXCEPTION (-20001,'Invalid aggregate delta');
BEGIN
 BEGIN TRANSACTION;
 DELETE FROM DELTA_JOURNAL;
 INSERT INTO DELTA_JOURNAL SELECT '''+','.join(tuning.KEYS)+','+signed+''' FROM SALES_CHANGE_FEED GROUP BY '''+','.join(tuning.KEYS)+''';
 stage_query := SQLID;
 SELECT COUNT(*) INTO :group_count FROM DELTA_JOURNAL;
 IF (group_count=0) THEN
  COMMIT;
  RETURN OBJECT_CONSTRUCT('groups',0,'no_op',TRUE,'rolled_back',FALSE,'stage_query_id',stage_query);
 END IF;
 SELECT COUNT(*) INTO :violation_count FROM DELTA_JOURNAL S LEFT JOIN AGG_JOURNAL T USING (SALE_DATE,STORE_KEY,DEPARTMENT_KEY)
 WHERE (T.SALE_DATE IS NULL AND S.LINE_COUNT<=0) OR (T.SALE_DATE IS NOT NULL AND
 (T.LINE_COUNT+S.LINE_COUNT<0 OR (T.LINE_COUNT+S.LINE_COUNT=0 AND ('''+invalid+'''))));
 IF (violation_count<>0) THEN RAISE invalid_delta; END IF;
 SELECT LISTAGG(CHR(39) || TO_CHAR(SALE_DATE,'YYYY-MM-DD') || CHR(39) || '::DATE',',') WITHIN GROUP (ORDER BY SALE_DATE)
 INTO :date_literals FROM (SELECT DISTINCT SALE_DATE FROM DELTA_JOURNAL);
 merge_statement := REPLACE('''+"'"+merge.replace("'","''")+"'"+''', '{{DATES}}',date_literals);
 EXECUTE IMMEDIATE :merge_statement;
 merged_rows := SQLROWCOUNT;
 merge_query := SQLID;
 IF (ROLLBACK_DRILL) THEN
  ROLLBACK;
 ELSE
  COMMIT;
 END IF;
 RETURN OBJECT_CONSTRUCT('groups',group_count,'no_op',FALSE,'rolled_back',ROLLBACK_DRILL,
  'stage_query_id',stage_query,'merge_query_id',merge_query,'rows_affected',merged_rows);
EXCEPTION WHEN OTHER THEN
 ROLLBACK;
 RAISE;
END;
$$'''


def apply_journal(cur,rollback=False):
    started=time.perf_counter()
    cur.execute('CALL APPLY_JOURNAL_ROLLUP('+('TRUE' if rollback else 'FALSE')+')')
    row=cur.fetchone()[0];report=json.loads(row) if isinstance(row,str) else row
    return dict(client_ms=round((time.perf_counter()-started)*1000,3),procedure_result=report)


def run(conn,output,repetitions=5):
    output.mkdir(parents=True,exist_ok=True)
    result=dict(started_at_utc=datetime.now(timezone.utc).isoformat(),kind='Append-only journal plus atomic Snowflake procedure versus full 10M rollup',synthetic=True,repetitions=repetitions,samples=[])
    with conn.cursor() as cur:
        lab.require_lab_warehouse(cur);result['monitor_before']=scale_studio.headroom(cur)
        try:
            cur.execute('USE ROLE SYSADMIN');cur.execute('USE WAREHOUSE RETAIL_LAB_WH')
            cur.execute('ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS=90')
            cur.execute('ALTER SESSION SET STATEMENT_QUEUED_TIMEOUT_IN_SECONDS=15')
            cur.execute('ALTER SESSION SET USE_CACHED_RESULT=FALSE')
            cur.execute("ALTER SESSION SET QUERY_TAG='retail_journal_tuning_setup'")
            if scale_studio.records(cur,"SHOW SCHEMAS LIKE 'TUNING_JOURNAL' IN DATABASE RETAIL_ANALYTICS_LAB"):
                raise RuntimeError('TUNING_JOURNAL exists; refusing to reset existing work')
            preserved=tuning.original_state(cur)
            if preserved[0]!=10_000_000:raise RuntimeError('Expected existing 10M source')
            cur.execute('CREATE SCHEMA '+SCHEMA);cur.execute('USE SCHEMA '+SCHEMA)
            for target,source in [('FACT_SALES_CDC','FACT_SALES'),('AGG_JOURNAL','AGG_SALES_DAILY'),('AGG_FULL_REBUILD','AGG_SALES_DAILY')]:
                cur.execute('CREATE TRANSIENT TABLE '+target+' CLONE '+tuning.SOURCE+'.'+source)
            cur.execute('CREATE TRANSIENT TABLE DELTA_JOURNAL LIKE AGG_JOURNAL')
            cur.execute('CREATE TRANSIENT TABLE SALES_CHANGE_JOURNAL AS SELECT LINE_ID,0::NUMBER(18,0) AS BATCH_NO,1::NUMBER(1,0) AS CHANGE_SIGN,'+','.join(tuning.KEYS+tuning.MEASURES)+' FROM FACT_SALES_CDC WHERE FALSE')
            cur.execute('CREATE TRANSIENT TABLE JOURNAL_BATCHES (BATCH_NO NUMBER(18,0),APPLIED_AT TIMESTAMP_LTZ)')
            cur.execute('CREATE STREAM SALES_CHANGE_FEED ON TABLE SALES_CHANGE_JOURNAL APPEND_ONLY=TRUE SHOW_INITIAL_ROWS=FALSE')
            ddl=procedure_sql();(output/'procedure-reviewed.sql').write_text(ddl+'\n')
            cur.execute(ddl)
            for batch in range(repetitions+1):
                scale_studio.headroom(cur)
                cur.execute("ALTER SESSION SET QUERY_TAG='retail_journal_tuning_batch_"+str(batch)+"'")
                if not tuning.mutate_source(cur,batch,journal=True):raise RuntimeError('Unexpected duplicate source batch')
                if tuning.scalar(cur,'SELECT COUNT(*) FROM SALES_CHANGE_FEED')!=22:raise RuntimeError('Expected 22 signed journal rows')
                if batch==0:
                    before=tuning.gold_state(cur,'AGG_JOURNAL');probe=apply_journal(cur,True)
                    result['rollback_probe']=dict(aggregate_unchanged=tuning.gold_state(cur,'AGG_JOURNAL')==before,stream_rows_after=tuning.scalar(cur,'SELECT COUNT(*) FROM SALES_CHANGE_FEED'),procedure=probe['procedure_result'])
                    if not result['rollback_probe']['aggregate_unchanged'] or result['rollback_probe']['stream_rows_after']!=22:raise RuntimeError('Journal rollback lost data')
                order=('journal','full') if batch%2==0 else ('full','journal')
                sample=dict(batch=batch,warmup=batch==0,stream_rows=22,variant_order=order)
                for variant in order:sample[variant]=apply_journal(cur) if variant=='journal' else tuning.full_rebuild(cur)
                sample['reconciliation']=tuning.reconcile(cur,'AGG_JOURNAL','SALES_CHANGE_FEED')
                ids=dict(sample['full']['query_ids'])
                ids['journal_grouping']=sample['journal']['procedure_result']['stage_query_id']
                ids['journal_merge']=sample['journal']['procedure_result']['merge_query_id']
                sample['profiles']={name:tuning.profile(cur,qid) for name,qid in ids.items()}
                result['samples'].append(sample)
                (output/'journal-raw.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
                print('Journal batch '+str(batch)+': exact aggregates match; 22 append-only rows consumed.',flush=True)
            before=tuning.gold_state(cur,'AGG_JOURNAL')
            cur.execute('SELECT COUNT(*),HASH_AGG(*) FROM SALES_CHANGE_JOURNAL');journal_before=tuple(cur.fetchone())
            replayed=tuning.mutate_source(cur,repetitions,journal=True)
            retry=apply_journal(cur)
            cur.execute('SELECT COUNT(*),HASH_AGG(*) FROM SALES_CHANGE_JOURNAL');journal_after=tuple(cur.fetchone())
            result['duplicate_and_empty_retry']=dict(source_batch_skipped=not replayed,journal_unchanged=journal_before==journal_after,aggregate_unchanged=before==tuning.gold_state(cur,'AGG_JOURNAL'),procedure=retry['procedure_result'])
            if not all(result['duplicate_and_empty_retry'][k] for k in ('source_batch_skipped','journal_unchanged','aggregate_unchanged')):raise RuntimeError('Duplicate retry changed data')
            result['final_reconciliation']=tuning.reconcile(cur,'AGG_JOURNAL','SALES_CHANGE_FEED')
            result['final_data_checks']=tuning.validate_model(cur,'AGG_JOURNAL')
            if tuning.original_state(cur)!=preserved:raise RuntimeError('Original source changed')
            result['original_source_unchanged']=True
            measured=[s for s in result['samples'] if not s['warmup']]
            result['timing_summary']={v:dict(client_median_ms=round(statistics.median(s[v]['client_ms'] for s in measured),3),client_min_ms=min(s[v]['client_ms'] for s in measured),client_max_ms=max(s[v]['client_ms'] for s in measured)) for v in ('full','journal')}
            result['passed']=True
        finally:
            cur.execute('ROLLBACK');result['warehouse_state_at_end']=suspend(cur)
            result['monitor_after']=scale_studio.monitor(cur)
            result['finished_at_utc']=datetime.now(timezone.utc).isoformat()
            (output/'journal-raw.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connection-name',default='retail_lab');parser.add_argument('--prompt-password',action='store_true')
    parser.add_argument('--out',type=Path,default=lab.ROOT/'.local/journal-tuning')
    args=parser.parse_args()
    try:
        with lab.connect(args.connection_name,args.prompt_password) as connection:report=run(connection,args.out)
        print(json.dumps({k:report[k] for k in ['passed','timing_summary','warehouse_state_at_end','monitor_after']},indent=2))
    except Exception as exc:raise SystemExit(lab.safe_error(exc)) from None
