"""Export selected scale measurements without connection identifiers or raw queries."""
from __future__ import annotations
import argparse
import json
from decimal import Decimal
import math
import statistics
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


def native(source,target):
    variants=('detail','summary','import')
    blocks={v:json.loads((source/f'native-{v}-benchmark.json').read_text(encoding='utf-8-sig')) for v in variants}
    current=json.loads((source/'native-current-inspect.json').read_text(encoding='utf-8-sig'))
    if not all(b.get('reconciled') for b in (*blocks.values(),current)):
        raise ValueError('Native source reconciliation is incomplete.')
    reference={x['query']:x['values'] for x in blocks['detail']['samples'] if x['repetition']==-1}
    comparisons=0
    for block in blocks.values():
        for sample in block['samples']:
            expected=reference[sample['query']];actual=sample['values']
            if len(expected)!=len(actual):raise ValueError('Native query row counts differ.')
            for lhs,rhs in zip(expected,actual):
                if lhs.keys()!=rhs.keys():raise ValueError('Native query columns differ.')
                for key in lhs:
                    if isinstance(lhs[key],(float,int)) and isinstance(rhs[key],(float,int)):
                        tolerance=Decimal('0.000000001') if any(x in key for x in ('Margin','Share','YoY')) else Decimal('.005')
                        if abs(Decimal(str(lhs[key]))-Decimal(str(rhs[key])))>tolerance:
                            raise ValueError('Native business results differ: '+key)
                    elif lhs[key]!=rhs[key]:raise ValueError('Native query labels differ.')
                    comparisons+=1
    queries=[]
    for query in reference:
        row=dict(query=query,results={})
        for variant in variants:
            values=[x['clientMs'] for x in blocks[variant]['samples'] if x['query']==query and x['repetition']>=0]
            if len(values)!=10:raise ValueError('Expected ten measured native repetitions.')
            row['results'][variant]=dict(repetitions=10,median_ms=round(statistics.median(values),3),
                p95_ms=round(sorted(values)[math.ceil(.95*len(values))-1],3),
                min_ms=round(min(values),3),max_ms=round(max(values),3))
        row['detail_to_import_ratio']=round(row['results']['detail']['median_ms']/row['results']['import']['median_ms'],3)
        queries.append(row)
    processing={}
    for variant in ('summary','import','current'):
        d=json.loads((source/f'native-processing-{variant}.json').read_text(encoding='utf-8-sig'))
        processing[variant]={k:d[k] for k in ('variant','mode','nativeProcessingMs','observedAtUtc')}
    history=json.loads((source/'native-source-history-private.json').read_text())
    source_queries={}
    for view in ('REPORT_DETAIL','REPORT_MONTHLY','REPORT_CURRENT_MONTHLY'):
        rows=[x for x in history if view in x['query_text']]
        selects=[x for x in rows if x['query_text'].lstrip().upper().startswith('SELECT')]
        source_queries[view]=dict(selects_observed=len(selects),selects_with_nonzero_scan=sum(bool(x['bytes_scanned']) for x in selects),
                                 maximum_rows_returned=max((x['rows_produced'] for x in selects),default=None))
    cache=source/'reports-v2/detail/StoreOperations.SemanticModel/.pbi/cache.abf'
    result=dict(observed_at_utc=current['observedAtUtc'],synthetic=True,
        kind='Actual native Power BI Desktop semantic-model query comparison',tables=3,measures=24,
        measured_queries=120,warmup_queries=12,numeric_and_label_comparisons=comparisons,
        all_variant_results_match=True,method='Three sequential variant blocks; four matched DAX queries; one warm-up and ten measured repetitions; native semantic cache cleared before every query.',
        warehouse='Gen1 Medium for both DirectQuery variants; warehouse data cache available; source SELECT scans confirm computation.',
        queries=queries,initial_totals=blocks['import']['totals'],current_totals=current['totals'],
        native_processing=processing,native_source_selects=source_queries,
        saved_import_cache_bytes=cache.stat().st_size if cache.exists() else None,
        limits=['ADOMD client round trips include DAX and connector work; they do not measure page rendering.',
                'The Import model holds monthly summaries, not 100M transaction rows.',
                'Model source and storage mode were changed explicitly; automatic composite aggregation routing is not claimed.',
                'Variant blocks ran in fixed order; cold startup and production concurrency were not benchmarked.',
                'The final 101M reconciliation switches to the delivered current summary; it is not a deployed Service incremental refresh policy.',
                'Saved ABF cache size is an on-disk artifact measurement, not loaded RAM or total PBIX size.'])
    target.write_text(json.dumps(result,indent=2)+'\n')
    return result


def native_chart(evidence,path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    labels={'all_totals':'Chain totals','year_region':'Year · regions',
            'year_store':'Year · 120 stores','store_decisions':'Store decisions'}
    colors={'detail':('Detail DirectQuery','#082D4A'),'summary':('Summary DirectQuery','#168BA4'),'import':('Summary Import','#00AFA0')}
    fig,ax=plt.subplots(figsize=(12,6.9),facecolor='white');ax.set_facecolor('white')
    y=np.arange(4);height=.23
    for i,(variant,(title,color)) in enumerate(colors.items()):
        values=[next(q['results'][variant]['median_ms'] for q in evidence['queries'] if q['query']==name) for name in labels]
        bars=ax.barh(y+(i-1)*height,values,height=height*.88,label=title,color=color,zorder=3)
        ax.bar_label(bars,labels=[f'{v:,.1f} ms' for v in values],padding=5,fontsize=10,color='#082D4A')
    ax.set_yticks(y,list(labels.values()));ax.invert_yaxis();ax.set_xlim(0,2050)
    ax.set_xlabel('Median native Power BI query round trip (milliseconds)',labelpad=13)
    ax.grid(axis='x',color='#E5ECEF',zorder=0);ax.tick_params(axis='y',length=0,pad=12)
    ax.legend(loc='upper right',frameon=False)
    fig.suptitle('The same retail questions, measured in Power BI.',x=.035,y=.96,ha='left',fontsize=19,fontweight='bold',color='#082D4A')
    fig.text(.035,.889,'100M-line source · 10 measured repetitions · local semantic cache cleared before every query',fontsize=11,color='#476171')
    fig.text(.035,.033,'Actual Desktop semantic-model queries, not page-load durations. The Import model stores 2,880 monthly rows.',fontsize=9,color='#476171')
    fig.subplots_adjust(left=.19,right=.96,top=.82,bottom=.15)
    fig.savefig(path,dpi=160,facecolor='white');plt.close(fig)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=ROOT/'.local/showcase-100m')
    a=p.parse_args();evidence=publish(a.source,ROOT/'docs/evidence/100m-showcase.json')
    chart(evidence,ROOT/'docs/images/performance/100m-sql-comparison.png')
    if (a.source/'native-import-benchmark.json').exists():
        measured=native(a.source,ROOT/'docs/evidence/100m-native-powerbi.json')
        native_chart(measured,ROOT/'docs/images/performance/100m-native-powerbi.png')
    print('Published selected scale evidence and a measured query comparison chart.')
