"""Bind copies of the finished Store Operations report to the 100M-row showcase."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import shutil
import uuid

from connected_proof_report import label, write, literal, color

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'powerbi/dashboards/store-operations'
VARIANTS = {
    'detail': ('REPORT_DETAIL', 'directQuery', '100M SOURCE | CONNECTED DIRECTQUERY'),
    'summary': ('REPORT_MONTHLY', 'directQuery', '100M SOURCE | MONTHLY DIRECTQUERY'),
    'import': ('REPORT_MONTHLY', 'import', '100M SOURCE | CONNECTED MONTHLY IMPORT'),
    'current': ('REPORT_CURRENT_MONTHLY', 'import', '101M SOURCE | CONNECTED MONTHLY IMPORT'),
}


def create(server, output, variant):
    if not re.fullmatch(r'[A-Za-z0-9.-]+\.snowflakecomputing\.com', server):
        raise ValueError('Expected a Snowflake hostname without protocol or credentials.')
    if variant not in VARIANTS:
        raise ValueError('Unknown report variant.')
    view, mode, caption = VARIANTS[variant]
    target = output/variant
    if target.exists():
        raise FileExistsError('Use a fresh output directory; existing reports are preserved.')
    shutil.copytree(SOURCE, target, ignore=shutil.ignore_patterns('.pbi', '*.pbix', '*.pbit', 'background.png', 'background.svg'))
    report = target/'StoreOperations.Report'
    # The runtime background is required, unlike the loose authoring previews.
    resources = report/'StaticResources/RegisteredResources'
    shutil.copy2(SOURCE/'StoreOperations.Report/StaticResources/RegisteredResources/background.png', resources/'background.png')
    model = target/'StoreOperations.SemanticModel/definition'
    for table, source_view in (('DimDate', 'REPORT_DATE'), ('DimStore', 'REPORT_STORE'), ('StoreMonthly', view)):
        path = model/'tables'/(table+'.tmdl')
        original = path.read_text(encoding='utf-8-sig')
        prefix = original.split('\tpartition ')[0]
        # Connector numeric types agree with TOM across all three variants.
        # Additional M numeric conversions prevented DirectQuery folding in
        # Desktop. Financial results
        # are reconciled to Snowflake fixed decimals before timings are accepted.
        prefix = re.sub(r'dataType: (int64|decimal)', 'dataType: double', prefix)
        expression = '''let
    Source = Snowflake.Databases('''+json.dumps(server)+''', "RETAIL_LAB_WH", [Role="RETAIL_LAB_REPORTER", Implementation="2.0"]),
    Database = Source{[Name="RETAIL_ANALYTICS_LAB",Kind="Database"]}[Data],
    Schema = Database{[Name="PERFORMANCE_100M",Kind="Schema"]}[Data],
    Data = Schema{[Name="'''+source_view+'''",Kind="View"]}[Data]
in
    Data'''
        path.write_text(prefix+'\tpartition '+table+' = m\n\t\tmode: '+mode+'\n\t\tsource =\n'+
                        '\n'.join('\t\t\t\t'+line for line in expression.splitlines())+'\n', encoding='utf-8')
    model_file = model/'model.tmdl'
    text = model_file.read_text()
    if mode == 'directQuery':
        text = text.replace('model Model\n', 'model Model\n\tdefaultMode: directQuery\n', 1)
    text += '\nannotation Retail100MShowcase = '+variant+'\n'
    model_file.write_text(text)
    for folder in (report, target/'StoreOperations.SemanticModel'):
        platform = folder/'.platform'
        if platform.exists():
            data = json.loads(platform.read_text(encoding='utf-8-sig'))
            data['config']['logicalId'] = str(uuid.uuid4())
            data['metadata']['displayName'] = 'Store Operations 100M '+variant
            write(platform, data)
    page = report/'definition/pages/Overview'
    # Native labels cover the snapshot captions only in these connected copies.
    overlays = [label('ConnectedSourceHeader', caption, 1060, 14, 525, 50, 12, '#FFFFFF'),
                label('ConnectedSourceFooter', 'Synthetic retail data | '+caption+' | 1:1 AgileTech Solutions', 20, 1068, 1560, 35, 12, '#F5F9FA')]
    for visual in overlays:
        obj = visual['visual']['objects']['text'][1]['properties']
        obj['fontColor']['solid']['color']['expr']['Literal']['Value'] = "'#082D4A'"
        obj['verticalAlignment']=literal("'middle'")
        fill='#FFFFFF' if visual['name'].endswith('Header') else '#F5F9FA'
        visual['visual']['visualContainerObjects']['background']=[{'properties':{
            'show':literal('true'),'color':color(fill),'transparency':literal('0D')}}]
        visual['visual']['visualContainerObjects']['padding']=[{'properties':{
            side:literal('0D') for side in ('top','left','right','bottom')}}]
        visual['visual']['visualContainerObjects']['visualHeader']=[{'properties':{'show':literal('false')}}]
        visual['visual']['objects']['fill'][1]['properties']['transparency']=literal('0D')
        write(page/'visuals'/visual['name']/'visual.json', visual)
    return target/'StoreOperations.pbip'


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--server', required=True)
    p.add_argument('--out', type=Path, default=ROOT/'.local/showcase-100m/reports')
    p.add_argument('--variant', choices=VARIANTS, required=True)
    a = p.parse_args()
    create(a.server, a.out, a.variant)
    print('Created a separate connected Store Operations project; original reports preserved.')
