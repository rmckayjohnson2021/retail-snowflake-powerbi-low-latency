"""Create a native Power BI Import project that reads the connected ingestion test from Snowflake."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
import uuid

ROOT=Path(__file__).resolve().parents[1]
SCHEMA='https://developer.microsoft.com/json-schemas/fabric/item/report/'
PROJECT='RetailIngestionProof'


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')


def literal(value):return {'expr':{'Literal':{'Value':value}}}
def color(value):return {'solid':{'color':literal("'"+value+"'")}}
def field(table,name,kind='Measure'):return {kind:{'Expression':{'SourceRef':{'Entity':table}},'Property':name}}


def visual(name,kind,x,y,w,h,roles=None,title=None):
    state={}
    for role,fields in (roles or {}).items():
        state[role]={'projections':[dict(field=f,queryRef=next(iter(f.values()))['Expression']['SourceRef']['Entity']+'.'+next(iter(f.values()))['Property'],nativeQueryRef=next(iter(f.values()))['Property']) for f in fields]}
    obj=dict(visualType=kind,query={'queryState':state},drillFilterOtherVisuals=True)
    obj['visualContainerObjects']={'background':[{'properties':{'show':literal('false')}}],'border':[{'properties':{'show':literal('false')}}]}
    if title:obj['visualContainerObjects']['title']=[{'properties':{'show':literal('true'),'text':literal("'"+title+"'"),'fontSize':literal('12D'),'fontColor':color('#082D4A')}}]
    if kind=='card':obj['objects']={'labels':[{'properties':{'color':color('#082D4A'),'fontSize':literal('28D')}}],'categoryLabels':[{'properties':{'show':literal('true'),'fontSize':literal('11D')}}]}
    return {'$schema':SCHEMA+'definition/visualContainer/2.1.0/schema.json','name':name,'position':dict(x=x,y=y,z=100,width=w,height=h,tabOrder=100),'visual':obj}


def label(name,text,x,y,w,h,size=15,fill=None):
    result=visual(name,'actionButton',x,y,w,h)
    result['visual'].pop('query')
    result['visual']['objects']={'text':[{'properties':{'show':literal('true')}},{'selector':{'id':'default'},'properties':{'text':literal("'"+text.replace("'","''")+"'"),'fontSize':literal(str(size)+'D'),'fontColor':color('white' if fill else '#082D4A'),'fontFamily':literal("'Segoe UI Semibold'"),'horizontalAlignment':literal("'left'")}}],
        'icon':[{'properties':{'show':literal('false')}}],
        'fill':[{'properties':{'show':literal('true' if fill else 'false')}},{'selector':{'id':'default'},'properties':{'fillColor':color(fill or 'white')}}],
        'outline':[{'properties':{'show':literal('false')}}]}
    return result


def create(server,output):
    if not re.fullmatch(r'[A-Za-z0-9.-]+\.snowflakecomputing\.com',server):
        raise ValueError('Supply a Snowflake hostname without protocol, path, or credentials')
    if any((output/(PROJECT+suffix)).exists() for suffix in ('.pbip','.Report','.SemanticModel')):
        raise FileExistsError('Choose a new output folder; existing proof project will not be overwritten')
    tables=[]
    columns=[('LINE_ID','int64'),('SALE_DATE','dateTime'),('STORE_KEY','int64'),('PRODUCT_KEY','int64'),('QUANTITY','int64'),('NET_SALES','decimal'),('COST_AMOUNT','decimal'),('SOURCE_VERSION','int64'),('INGESTED_AT','dateTime')]
    for name,predicate in [('HistorySales','[SALE_DATE] < #date(2026,12,30)'),('RecentSales','[SALE_DATE] >= #date(2026,12,30) and [SALE_DATE] < #date(2026,12,31)')]:
        expression='''let
 Source = Snowflake.Databases(SnowflakeServer, "RETAIL_LAB_WH", [Role="RETAIL_LAB_REPORTER", Implementation="2.0"]),
 Database = Source{[Name="RETAIL_ANALYTICS_LAB",Kind="Database"]}[Data],
 Schema = Database{[Name="INGESTION_PROOF",Kind="Schema"]}[Data],
 Sales = Schema{[Name="V_SALES_CURRENT",Kind="View"]}[Data],
 Filtered = Table.SelectRows(Sales, each '''+predicate+'''),
 Typed = Table.TransformColumnTypes(Filtered, {{"LINE_ID",Int64.Type},{"SALE_DATE",type date},{"STORE_KEY",Int64.Type},{"PRODUCT_KEY",Int64.Type},{"QUANTITY",Int64.Type},{"NET_SALES",Currency.Type},{"COST_AMOUNT",Currency.Type},{"SOURCE_VERSION",Int64.Type},{"INGESTED_AT",type datetime}})
in Typed'''
        table=dict(name=name,columns=[dict(name=c,dataType=t,sourceColumn=c,summarizeBy='none',formatString='$#,0.00' if t=='decimal' else 'yyyy-MM-dd HH:mm:ss' if c=='INGESTED_AT' else 'yyyy-MM-dd' if t=='dateTime' else '#,0') for c,t in columns],partitions=[dict(name=name,mode='import',source=dict(type='m',expression=expression))])
        tables.append(table)
    total='SUM(HistorySales[{0}])+SUM(RecentSales[{0}])'
    measures=[('Net Sales',total.format('NET_SALES'),'$#,0.00'),('Gross Profit','[Net Sales]-('+total.format('COST_AMOUNT')+')','$#,0.00'),
              ('Active Sales Lines','COUNTROWS(HistorySales)+COUNTROWS(RecentSales)','#,0'),('History Rows','COUNTROWS(HistorySales)','#,0'),
              ('Recent Rows','COUNTROWS(RecentSales)','#,0'),('Latest Source Version','MAX(RecentSales[SOURCE_VERSION])','0'),
              ('Units',total.format('QUANTITY'),'#,0'),('Latest Ingested UTC','MAX(RecentSales[INGESTED_AT])','yyyy-MM-dd HH:mm:ss')]
    tables[1]['measures']=[dict(name=n,expression=e,formatString=f) for n,e,f in measures]
    model=output/(PROJECT+'.SemanticModel');report=output/(PROJECT+'.Report')
    write(model/'definition.pbism',{'version':'4.0','settings':{}})
    write(model/'model.bim',dict(name=PROJECT,compatibilityLevel=1600,model=dict(culture='en-US',sourceQueryCulture='en-US',defaultPowerBIDataSourceVersion='powerBI_V3',
        expressions=[dict(name='SnowflakeServer',kind='m',expression=json.dumps(server)+' meta [IsParameterQuery=true,Type="Text",IsParameterQueryRequired=true]')],
        tables=tables,annotations=[dict(name='PBI_TimeIntelligenceEnabled',value='0'),dict(name='RetailIngestionProof',value='true')],dataAccessOptions=dict(legacyRedirects=True,returnErrorValuesAsNull=True))))
    for folder,kind in [(model,'SemanticModel'),(report,'Report')]:
        write(folder/'.platform',{'$schema':'https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json','metadata':dict(type=kind,displayName=PROJECT),'config':dict(version='2.0',logicalId=str(uuid.uuid5(uuid.NAMESPACE_URL,'https://example.invalid/retail-proof/'+kind)))})
    write(output/(PROJECT+'.pbip'),dict(version='1.0',artifacts=[{'report':{'path':PROJECT+'.Report'}}],settings=dict(enableAutoRecovery=True)))
    write(report/'definition.pbir',{'$schema':SCHEMA+'definitionProperties/2.0.0/schema.json','version':'4.0','datasetReference':{'byPath':{'path':'../'+PROJECT+'.SemanticModel'}}})
    write(report/'definition/version.json',{'$schema':SCHEMA+'definition/versionMetadata/1.0.0/schema.json','version':'2.0.0'})
    write(report/'StaticResources/RegisteredResources/AgileTech.json',json.loads((ROOT/'powerbi/agiletech-retail-theme.json').read_text(encoding='utf-8-sig')))
    write(report/'definition/report.json',{'$schema':SCHEMA+'definition/report/3.0.0/schema.json',
        'themeCollection':{'customTheme':{'name':'AgileTech.json','reportVersionAtImport':{'visual':'2.1.0','page':'2.0.0','report':'3.0.0'},'type':'RegisteredResources'}},
        'resourcePackages':[{'name':'RegisteredResources','type':'RegisteredResources','items':[{'name':'AgileTech.json','path':'AgileTech.json','type':'CustomTheme'}]}]})
    write(report/'definition/pages/pages.json',{'$schema':SCHEMA+'definition/pagesMetadata/1.0.0/schema.json','pageOrder':['Proof'],'activePageName':'Proof'})
    page=report/'definition/pages/Proof'
    write(page/'page.json',{'$schema':SCHEMA+'definition/page/2.0.0/schema.json','name':'Proof','displayName':'Connected ingestion proof','displayOption':'FitToPage','width':1280,'height':820,'objects':{'background':[{'properties':{'color':color('#F5F9FA'),'transparency':literal('0D')}}]}})
    visuals=[label('Header','CONNECTED INGESTION PROOF',24,18,1230,72,26,'#082D4A'),
             label('Subtitle','External CSV  >  Snowflake  >  Power BI Import',32,100,1200,36,18),
             label('Brand','1:1 AgileTech Solutions | Retail Analytics Studio',32,146,1200,28,12)]
    for i,name in enumerate(['Active Sales Lines','Net Sales','Gross Profit','History Rows','Recent Rows','Latest Source Version']):
        visuals.append(visual('KPI'+str(i),'card',30+(i%3)*410,205+(i//3)*145,390,120,{'Values':[field('RecentSales',name)]},name))
    visuals.append(visual('Ingested','card',30,510,1200,95,{'Values':[field('RecentSales','Latest Ingested UTC')]},'Source ingestion watermark (UTC)'))
    visuals += [label('HowTo','Load a known batch. Refresh the model. Reconcile the change.',32,635,1200,40,19),
                label('Mode','Separate connected proof | History / recent Import tables | Synthetic source files',32,695,1200,35,13),
                label('Boundary','Selective Desktop table refresh; no Power BI Service refresh policy claimed.',32,744,1200,32,12)]
    for v in visuals:write(page/'visuals'/v['name']/'visual.json',v)
    print('Generated a separate connected Import project; no source queries executed. Run prepare_ingestion_project.ps1 before opening.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server',required=True)
    parser.add_argument('--out',type=Path,default=ROOT/'.local/ingestion-proof/report')
    args=parser.parse_args();create(args.server,args.out)
