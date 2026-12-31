"""Draw the performance summary from the published native and Snowflake results.

The figure separates model-query latency, source-query duration, and the amount
of data needed for monthly reporting. It can be rebuilt without Snowflake access.
"""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]


def render():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch

    native = json.loads((ROOT / 'docs/evidence/100m-native-powerbi.json').read_text())
    source = json.loads((ROOT / 'docs/evidence/100m-showcase.json').read_text())
    decision = next(q for q in native['queries'] if q['query'] == 'store_decisions')
    times = [decision['results'][v]['median_ms'] for v in ('detail', 'summary', 'import')]
    assert native['all_variant_results_match']
    assert all(decision['results'][v]['repetitions'] == 10 for v in ('detail', 'summary', 'import'))
    ratio = times[0] / times[2]
    reduction = 100 * (1 - times[2] / times[0])
    sql = {q['source']: q['total_elapsed_time_median'] for q in source['sql_benchmark']['results']
           if q['workload'] == 'year_region'}
    profiles = [p for p in source['representative_profiles'] if p['workload'] == 'month_store']
    counts = {}
    for p in profiles:
        fact = next(t for t in p['table_scans'] if t['table'].startswith('FACT_SALES_')) if p['source'] != 'REPORT_MONTHLY' else None
        if fact:
            counts[p['source']] = fact['pruning']['partitions_scanned']
    pruning = 100 * (1 - counts['REPORT_ORDERED'] / counts['REPORT_DETAIL'])
    monthly_rows = source['build']['sources']['REPORT_MONTHLY']['rows']
    baseline_rows = source['build']['sources']['REPORT_DETAIL']['rows']

    navy, teal, mint, muted = '#082D4A', '#087B70', '#8EF0DD', '#486779'
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'text.color': navy})
    fig = plt.figure(figsize=(12, 8), facecolor='#F3F8FA')
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_axis_off()
    ax.add_patch(FancyBboxPatch((.025, .535), .95, .435, boxstyle='round,pad=0,rounding_size=.022',
                               facecolor=navy, edgecolor=navy))
    ax.text(.055, .923, 'RETAIL ANALYTICS STUDIO  /  MEASURED PERFORMANCE',
            fontsize=10, fontweight='bold', color=mint, va='top')
    ax.text(.055, .852, f'{ratio:.0f}×', fontsize=68, fontweight='bold', color='white', va='top')
    ax.text(.31, .822, 'faster on the store-decision query', fontsize=19, fontweight='bold', color='white', va='top')
    ax.text(.31, .769, f'{reduction:.1f}% less query wait · equivalent business results', fontsize=12, color=mint, va='top')
    stages = [('01  TRANSACTION DETAIL', 'DirectQuery baseline'),
              ('02  MONTHLY SUMMARY', 'DirectQuery over prepared totals'),
              ('03  FOCUSED IMPORT', 'Monthly totals inside Power BI')]
    for i, ((label, description), value) in enumerate(zip(stages, times)):
        x = .055 + i * .306
        ax.text(x, .678, label, fontsize=10, color=mint, fontweight='bold', va='top')
        ax.text(x, .637, f'{value:,.1f} ms', fontsize=25, color='white', fontweight='bold', va='top')
        ax.text(x, .583, description, fontsize=9, color='#D8EAF0', va='top')

    ax.text(.055, .494, 'THE IMPROVEMENT EXTENDS TO THE DATA FOUNDATION',
            fontsize=10, fontweight='bold', color=teal, va='top')
    cards = [
        (f"{sql['REPORT_DETAIL'] / sql['REPORT_MONTHLY']:.1f}×", 'Faster Snowflake query',
         f"{sql['REPORT_DETAIL']:g} → {sql['REPORT_MONTHLY']:g} ms median\nBroad regional totals; same warehouse"),
        (f'{pruning:.0f}%', 'Fewer partitions scanned',
         f"{counts['REPORT_DETAIL']} → {counts['REPORT_ORDERED']} partitions\nRepresentative monthly detail scan"),
        (f'{baseline_rows / monthly_rows:,.0f}×', 'Fewer fact rows for monthly reporting',
         f'{baseline_rows / 1_000_000:g}M → {monthly_rows:,} monthly rows\nTransaction history remains in Snowflake'),
    ]
    for i, (number, title, body) in enumerate(cards):
        x = .04 + i * .311
        ax.add_patch(FancyBboxPatch((x, .235), .298, .217, boxstyle='round,pad=0,rounding_size=.015',
                                   facecolor='white', edgecolor='#CDDEE5', linewidth=.8))
        ax.text(x + .018, .427, number, fontsize=32, fontweight='bold', color=teal, va='top')
        ax.text(x + .018, .356, title, fontsize=9.1, fontweight='bold', va='top')
        ax.text(x + .018, .313, body, fontsize=8.5, color=muted, linespacing=1.8, va='top')
    ax.text(.055, .19, '120 native query timings · 120 source query timings · 20,724 returned-value/label comparisons matched',
            fontsize=10, fontweight='bold', va='top')
    ax.text(.055, .144, '100M-line synthetic baseline · four questions × three variants × ten measured runs per engine',
            fontsize=10, color=muted, va='top')
    ax.text(.055, .099, 'Native timings are model-query round trips, not complete page loads. Variants ran in sequential blocks.\n'
            'Local semantic cache cleared per native query; source result reuse disabled, warehouse data cache allowed.\n'
            'Fact-row reduction changes reporting grain; it does not measure byte compression. Source query clocks differ.',
            fontsize=8.4, color=muted, va='top', linespacing=1.6)
    output = ROOT / 'docs/images/performance/performance-results.png'
    fig.savefig(output, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f'Wrote {output.relative_to(ROOT)} from published evidence.')


if __name__ == '__main__':
    render()
