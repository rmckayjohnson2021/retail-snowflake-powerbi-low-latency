"""Calculate promotion scenarios and contribution drivers with deterministic Decimal arithmetic."""
from __future__ import annotations
from calendar import monthrange
from decimal import Decimal
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
D=lambda x:Decimal(str(x))
DEFAULT=dict(weeks=4,exposure=30,price=-5,lift=15,cannibal=20,cost=0,variable=.5,fixed=75)
CONTROLS=[
    dict(key='weeks',label='Test duration',min=1,max=12,step=1,unit='weeks',hint='Normalized from the reference period’s daily average.'),
    dict(key='exposure',label='Sales exposed to test',min=0,max=100,step=5,unit='%',hint='Assumed share of baseline sales and units affected.'),
    dict(key='price',label='Net price change',min=-15,max=10,step=.5,unit='%',hint='Incremental to observed net prices; negative means an extra discount.'),
    dict(key='lift',label='Gross unit-volume change',min=-20,max=50,step=1,unit='%',hint='An assumption, not an elasticity or causal uplift estimate.'),
    dict(key='cannibal',label='Substitution on volume gains',min=0,max=100,step=5,unit='%',hint='Share of positive volume gain replacing other sales; no reduction of downside.'),
    dict(key='cost',label='Unit cost change',min=-10,max=20,step=1,unit='%',hint='Applied only to exposed units; negative means supplier savings.'),
    dict(key='variable',label='Extra variable test cost',min=0,max=5,step=.5,unit='%',hint='Additional expense as a share of projected exposed net sales.'),
    dict(key='fixed',label='Fixed test cost / store',min=0,max=250,step=25,unit='$',hint='One-time incremental cost for each active selected store.'),
]
PRESETS=[
 dict(id='promotion',name='Promotion test',short='Price × volume',values=DEFAULT),
 dict(id='basket',name='Basket expansion',short='Volume × substitution',values=dict(DEFAULT,price=0,lift=8,cannibal=25,exposure=25,fixed=50)),
 dict(id='supplier',name='Supplier savings',short='Unit cost × coverage',values=dict(DEFAULT,price=0,lift=0,cannibal=0,cost=-5,exposure=50,variable=0,fixed=25)),
 dict(id='pricing',name='Price move',short='Price × volume trade-off',values=dict(DEFAULT,price=2,lift=-2,cannibal=0,exposure=40,variable=0,fixed=50)),
]

def period_days(year,quarter=None):
    months=range(1,13) if quarter is None else range((quarter-1)*3+1,quarter*3+1)
    return sum(monthrange(year,m)[1] for m in months)

def baseline(rows,year=2026,quarter=4,region=None,store=None,weeks=4):
    selected=[r for r in rows if r['month'].startswith(str(year)) and (quarter is None or (int(r['month'][5:7])-1)//3+1==quarter) and (region is None or r['region']==region) and (store is None or r['storeKey']==store)]
    factor=D(weeks)*7/D(period_days(year,quarter))
    return dict(net=D(sum(r['net'] for r in selected))/100*factor,cost=D(sum(r['cost'] for r in selected))/100*factor,units=D(sum(r['units'] for r in selected))*factor,stores=len({r['storeKey'] for r in selected}),days=period_days(year,quarter))

def project(b,settings):
    n,c=D(b['net']),D(b['cost']);e,p,l,k,dc,v=[D(settings[x])/100 for x in ['exposure','price','lift','cannibal','cost','variable']]
    g=1+l-max(l,D(0))*k
    revenue=n*((1-e)+e*g*(1+p))
    cogs=c*((1-e)+e*g*(1+dc))
    variable=n*e*g*(1+p)*v;fixed=D(b['stores'])*D(settings['fixed'])
    profit=n-c;contribution=revenue-cogs-variable-fixed
    a=e*(n*(1+p)*(1-v)-c*(1+dc))
    required=None
    if e>0 and a>0:
        effective=(profit*e+fixed)/a-1
        if effective<=0:required=effective
        elif k<1:required=effective/(1-k)
    return dict(baselineSales=n,baselineContribution=profit,revenue=revenue,cogs=cogs,grossProfit=revenue-cogs,variableCost=variable,fixedCost=fixed,contribution=contribution,delta=contribution-profit,revenueDelta=revenue-n,units=D(b['units'])*((1-e)+e*g),multiplier=g,breakEvenLift=required,
                volumeEffect=profit*e*(g-1),priceEffect=n*e*g*p,costEffect=-c*e*g*dc,variableEffect=-variable,fixedEffect=-fixed)

def load_rows():return json.loads((ROOT/'design/store-operations/data.json').read_text())['rows']

def write_config():
    folder=ROOT/'design/experiment-lab';folder.mkdir(parents=True,exist_ok=True)
    config=dict(version='1.0',default=DEFAULT,controls=CONTROLS,presets=PRESETS,defaultScope=dict(year=2026,quarter=4,region='all',store='all'),source='Existing reconciled synthetic month/store aggregates',priceBasis='Change relative to observed net sales; existing discounts are already included',uncertainty='Low/high cases vary assumed gross volume change by -/+5 percentage points; not confidence intervals')
    text=json.dumps(config,separators=(',',':'),ensure_ascii=False)
    (folder/'config.json').write_text(text+'\n',encoding='utf-8')
    (folder/'config.js').write_text('window.EXPERIMENT_CONFIG = '+text+';\n',encoding='utf-8')

if __name__=='__main__':
    write_config();b=baseline(load_rows());print(json.dumps({k:float(v) if isinstance(v,Decimal) else v for k,v in project(b,DEFAULT).items()},indent=2))
