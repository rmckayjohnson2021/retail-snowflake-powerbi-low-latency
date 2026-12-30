"""Export selected scale measurements without connection identifiers or raw queries."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def publish(source, target):
    build=json.loads((source/'build-summary.json').read_text())
    bench=json.loads((source/'benchmark-summary.json').read_text())
    ingestion=json.loads((source/'ingestion-summary.json').read_text())
    profiles=json.loads((source/'sql-profiles-private.json').read_text())
    if not all(x.get('passed') for x in (build,bench,ingestion)):
        raise ValueError('Only complete successful executions can be published.')
    scans=[]
    for row in profiles:
        operators=[]
        for op in row['profile'].get('operators',[]):
            if op['operator_type']!='TableScan': continue
            stats=op['operator_statistics']; attrs=op['operator_attributes']
            name=attrs.get('table_name','').rsplit('.',1)[-1]
            operators.append(dict(table=name,output_rows=stats.get('output_rows'),
                pruning=stats.get('pruning'),io={k:stats.get('io',{}).get(k) for k in ('bytes_scanned','percentage_scanned_from_cache')}))
        scans.append(dict(workload=row['workload'],source=row['source'],repetition=0,
                          profile_available=row['profile']['available'],table_scans=operators))
    delivery={k:ingestion[k] for k in ('observed_at_utc','external_batch','landing_reconciled','before',
        'affected_month_store_groups','all_summary_rows_reconciled','after','replay_skipped_by_ledger',
        'replay_complete_fingerprints_unchanged','passed')}
    for phase in ('upload','copy','insert_detail','incremental_summary','full_rebuild','replay_copy'):
        delivery[phase]={k:v for k,v in ingestion[phase].items() if k!='query_id'}
    evidence=dict(observed_at_utc=bench['observed_at_utc'],synthetic=True,
        build={k:build[k] for k in ('steps','checks','sources','complete_row_fingerprints_match','passed')},
        sql_benchmark=bench['sql_benchmark'],representative_profiles=scans,external_delivery=delivery,
        monitor_observations=dict(before=build['monitor_before'],after_ingestion=ingestion['restored']['monitor']),
        limits=['SQL timings do not measure Power BI page rendering.',
                'Representative profiles describe one measured repetition; history metrics summarize ten repetitions.',
                'Monthly summaries support month/quarter/year store and region questions, not item or daily drill-through.',
                'Basket anchors are additive only when a whole five-line basket remains in one date/store group.',
                'The million-row delivery is one observed append batch; maintenance timings are not repeated medians.',
                'The single-writer ledger is not a general concurrent ingestion service.',
                'Resource-monitor readings are rounded and may lag; storage and serverless are excluded.'])
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(evidence,indent=2)+'\n')
    return evidence


def chart(evidence,path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    labels={'year_region':'Two years · regions','quarter_store':'Quarter · stores',
            'month_region':'Month · regions','month_store':'Month · selected stores'}
    sources={'REPORT_DETAIL':('Transaction detail','#082D4A'),
             'REPORT_ORDERED':('Date-ordered detail','#168BA4'),
             'REPORT_MONTHLY':('Monthly summary','#00AFA0')}
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,
        'axes.spines.right':False,'axes.spines.left':False,'axes.labelcolor':'#082D4A','text.color':'#082D4A'})
    fig,ax=plt.subplots(figsize=(12,6.9),facecolor='white');ax.set_facecolor('white')
    positions=np.arange(len(labels));height=.23
    for offset,(source,(title,color)) in enumerate(sources.items()):
        values=[next(x['total_elapsed_time_median'] for x in evidence['sql_benchmark']['results'] if x['source']==source and x['workload']==workload) for workload in labels]
        bars=ax.barh(positions+(offset-1)*height,values,height=height*.88,label=title,color=color,zorder=3)
        ax.bar_label(bars,labels=[f'{v:g} ms' for v in values],padding=6,fontsize=10,color='#082D4A')
    ax.set_yticks(positions,list(labels.values()));ax.invert_yaxis();ax.set_xlim(0,1000)
    ax.set_xlabel('Median Snowflake query duration (milliseconds)',labelpad=13)
    ax.grid(axis='x',color='#E5ECEF',zorder=0);ax.tick_params(axis='y',length=0,pad=12)
    ax.legend(loc='lower right',frameon=False,ncol=1)
    fig.suptitle('100 million sales lines. The same retail answers.',x=.035,y=.96,ha='left',fontsize=19,fontweight='bold')
    fig.text(.035,.889,'Gen1 Medium · persisted result reuse disabled · 10 measured repetitions per variant',fontsize=11,color='#476171')
    fig.text(.035,.033,'Measured source queries, not Power BI page loads. Warehouse data cache allowed. All compared results matched.',fontsize=9,color='#476171')
    fig.subplots_adjust(left=.23,right=.96,top=.82,bottom=.15)
    path.parent.mkdir(parents=True,exist_ok=True);fig.savefig(path,dpi=160,facecolor='white');plt.close(fig)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=ROOT/'.local/showcase-100m')
    a=p.parse_args();evidence=publish(a.source,ROOT/'docs/evidence/100m-showcase.json')
    chart(evidence,ROOT/'docs/images/performance/100m-sql-comparison.png')
    print('Published selected scale evidence and a measured query comparison chart.')
