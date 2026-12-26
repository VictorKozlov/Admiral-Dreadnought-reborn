"""Run the two finite experiment grids. Local tables only, one SQLite writer, restartable blocks."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from itertools import product
from pathlib import Path
from time import perf_counter
import json, math, os, sqlite3, traceback, sys, platform, csv
from . import config,engine,installed,national,evidence,fleet
from .__main__ import source_id
from economy.model import Inputs, Shock, settle, COSTS

GRID=dict(year=national.STARTS,seed=(271,577,811),shock=("peace","war","blockade","loss"),
          load=(.95,1.01,1.50),pressure=(.2,.4,.6),research=(.3,.55,.8),transport=(0.,.5,1.),
          policy=("fixed","buffer"),rule=("reference","gradual"))
AI=dict(year=national.STARTS,seed=GRID["seed"],difficulty=national.DIFFICULTIES,ai=(0,1))
HORIZON=60
BLOCK=12
FIELDS="cash low negative first_red research_paid research_zero deliveries first_delivery orders fleet expense budget operating rejected overloaded training transport_bill yard_projects yard_paid".split()
BASE="panel run nation year seed shock load pressure research transport policy rule difficulty human ai".split()
ANNUAL="cash exposure research_paid deliveries operating".split()
HEAD=BASE+["open_cash","open_budget"]+FIELDS
def setup(game):
    global PARAM,TABLES,NAMES
    PARAM,TABLES=installed.load(game)
    NAMES=sorted(TABLES.powers)

def grids(names):
    return {"policy":GRID,"strategy":{**AI,"human":tuple(names)}}

def jobs(names):
    for panel,axes in grids(names).items():
        for i,values in enumerate(product(*axes.values())):
            yield panel,i,dict(zip(axes,values))

def scenarios(a):
    return dict(version=1,months=HORIZON,start=str(a['year'])+'-01',seed=a['seed'],
                opening=dict(human=a.get('human','britain'),difficulty=a.get('difficulty','normal'),
                             ai_budgets=bool(a.get('ai')),draws="seeded"),events=[])

def raw_for(a):
    raw=scenarios(a)
    # Hold the price denominator constant across policy settings, shocks and rule variants.
    base=config.resolve(raw,PARAM,tables=TABLES)
    overrides=raw["opening"]["nations"]={}
    budgets={}
    for n in NAMES:
        item=base["nations"][n]
        b=settle(Inputs(**item["inputs"]),Shock(),params=PARAM)["budget"]
        budgets[n]=b
        if 'ai' in a:
            overrides[n]=dict(inputs=dict(fleet=.3*b,training_max=.2*b))
            continue
        overrides[n]=dict(policy=a["policy"],inputs=dict(tech=a["research"],transport=a["transport"],
                            training=.25,training_max=.2*b))
        yard=round(item["basis"]["shipyard"]["size"])
        def hull(share,rate,status,crew):
            w=round(share*yard)
            m=fleet.months(dict(kind="ship",weight=w,build_tech=1.),"Building")
            return dict(kind='ship',status=status,weight=w,tons=w,price=round(rate*b*m,2),crew=crew)
        units={'capital':hull(.85,a["pressure"],"Building",600),
               'escort':hull(.80,.20,"Normal",450),'followup':hull(.30,.18,"Planned",200)}
        work=sum(units[k]['tons'] for k in ('capital','escort'))
        ports=(work/a['load']-yard)/fleet.PARAMETERS["shipbuilding_capacity_ratio"]
        plan=dict(crew_pool=1200,home_capacity=ports,units=units,actions=[
             dict(month=3,vessel='escort',kind='repair',progress=20),
             dict(month=25,vessel='followup',kind='build'),dict(month=40,vessel='followup',kind='build'),
             dict(month=49,vessel='followup',kind='build')])
        raw.setdefault("fleets",{})[n]=plan
        for event in ("war","blockade"):
            if (event=="war" and a["shock"]!="peace") or (event=="blockade" and a["shock"]=="blockade"):
                raw["events"].append(dict(month=4,nation=n,kind=event,id=event+'_'+n,duration=12))
        if a["shock"]=="loss":
            raw["events"].append(dict(month=4,nation=n,kind="damage",id="loss_"+n,chance=1.,
                capacity_hit=.38,income_hit=.20,growth_hit=.12,repairs=0.))
    return raw,budgets

def evaluate(job):
    panel,i,a=job
    raw,budgets=raw_for(a)
    alt=dict(version=1,overload=a["rule"]) if a.get("rule")=="gradual" else None
    cfg=config.resolve(raw,PARAM,alt,TABLES)
    data=engine.run(cfg)
    assert len(data["rows"])==HORIZON*len(NAMES) and data["reason"]=="horizon"
    cases=[]
    annual=[]
    for pos,n in enumerate(NAMES):
        rows=data['rows'][pos::len(NAMES)]
        b=budgets[n]
        vals=[r["cash"] for r in rows]
        if panel=="policy":
            if not math.isclose(rows[2]["work_tons"]/rows[2]["work_limit"],a["load"],abs_tol=1e-10):
                raise ValueError('Unexpected month-three load')
        for m,r in enumerate(rows,1):
            if r["month"]!=m or r["nation"]!=n or not math.isfinite(r['cash']):
                raise ValueError("Bad month or nation")
            if not math.isclose(r["expenses"],sum(r[k] for k in COSTS),rel_tol=1e-12,abs_tol=.01):
                raise ValueError('Expense reconciliation')
        def total(k):return math.fsum(r[k] for r in rows)
        def first(pred):return next((r["month"] for r in rows if pred(r)),None)
        feat=[panel,i,n]+[a.get(k) for k in BASE[3:]]
        cases.append(feat+[rows[0]['opening'],b,vals[-1],min(vals),sum(x<-.01 for x in vals),
            first(lambda r:r["cash"]<-.01),total("research"),sum(r["research"]<=.01 for r in rows),
            rows[-1]['delivered'],first(lambda r:r["delivered"]),total("orders"),total("fleet")+total("orders"),
            total("expenses"),total("budget"),rows[-1].get("operational"),
            sum(r.get('proposals_rejected',0) for r in rows),sum(r.get('work_multiplier',1)>1. for r in rows),
            total("training"),total("shipping"),sum(r["shipyard_completed"] for r in rows),total("project_charge")])
        for j in range(1,6):
            segment=rows[12*(j-1):12*j]
            last=segment[-1]
            annual.append((panel,i,n,j,last["cash"],sum(r["cash"]<-.01 for r in segment),
                           math.fsum(r["research"] for r in segment),last["delivered"],last.get("operational")))
    return cases,annual,engine.digest(data['rows']) if i%503==0 or i<2 else None

def process(block):
    cases,annual,proof=[],[],[]
    for j in block:
        try:
            rows,years,signature=evaluate(j)
        except Exception:
            raise RuntimeError(f"Failed {j}\n"+traceback.format_exc())
        cases.extend(rows)
        annual.extend(years)
        if signature:proof.append((j[0],j[1],signature))
    return cases,annual,proof

def manifest(names):
    return dict(version=1,axes=grids(names),months=HORIZON,nations=names,block_size=BLOCK,build=evidence.BUILD,
            tables=installed.HASHES,model=source_id(),sweep=evidence.fingerprint(__file__),
            python=platform.python_version(),verified_game_replay=False,save_inputs=0)

def start_db(path,meta):
    con=sqlite3.connect(path,timeout=30)
    txt=json.dumps(meta,sort_keys=True)
    con.execute('create table if not exists provenance(spec text not null)')
    if prior:=con.execute('select spec from provenance').fetchone():
        if prior[0]!=txt:
            con.close()
            raise ValueError("Different inputs, implementation or Python version. Choose a new directory.")
    else:
        types=dict.fromkeys(HEAD,"real")
        for k in 'panel nation shock policy rule difficulty human'.split():types[k]='text'
        for k in 'run year seed ai negative first_red research_zero deliveries first_delivery operating rejected overloaded yard_projects'.split():types[k]='integer'
        con.execute('create table trials('+','.join(k+' '+v for k,v in types.items())+',primary key(panel,run,nation)) without rowid')
        con.execute('create table annual(panel text,run integer,nation text,anniv integer,cash real,exposure integer,research_paid real,deliveries integer,operating integer,primary key(panel,run,nation,anniv)) without rowid')
        con.execute('create table proof(panel text,run integer,ledger text,primary key(panel,run))')
        con.execute('create table blocks(id integer primary key, cases integer)')
        con.execute('insert into provenance values(?)',(txt,))
        con.commit()
    return con

def run(game,folder,workers,limit=None):
    start=perf_counter()
    if workers<1 or workers>max(1,os.cpu_count() or 1):raise ValueError('Invalid worker count')
    if folder.resolve().is_relative_to(game.resolve()) or any(s.lower()=="ultimate admiral dreadnoughts" for s in folder.resolve().parts):
        raise ValueError("Keep experiments outside the game and profile")
    setup(game)
    folder.mkdir(parents=True,exist_ok=True)
    tasks=list(jobs(NAMES))
    meta=manifest(NAMES)
    db=start_db(folder/'campaigns.sqlite',meta)
    (folder/'design.json').write_text(json.dumps(meta,indent=2),encoding="utf8")
    done={a:b for a,b in db.execute("select id,cases from blocks")}
    count=sum(done.values())
    pending=[(k,tasks[j:j+BLOCK]) for k,j in enumerate(range(0,len(tasks),BLOCK)) if k not in done]
    print('Planned',len(tasks),'world runs. Existing nation trials',count,'workers',workers,flush=True)
    todo=iter(pending[:limit])
    active={}
    last=0
    with ProcessPoolExecutor(max_workers=workers,initializer=setup,initargs=(game,)) as pool:
        while True:
            while len(active)<workers*2 and (job:=next(todo,None)) is not None:
                active[pool.submit(process,job[1])]=job[0]
            if not active:break
            for f in wait(active,return_when=FIRST_COMPLETED)[0]:
                idx=active.pop(f)
                cases,years,proof=f.result()
                with db:
                    db.executemany('insert into trials values('+','.join('?' for _ in HEAD)+')',cases)
                    db.executemany('insert into annual values(?,?,?,?,?,?,?,?,?)',years)
                    db.executemany('insert into proof values(?,?,?)',proof)
                    db.execute('insert into blocks values(?,?)',(idx,len(cases)))
                count+=len(cases)
            now=perf_counter()-start
            if now-last>15 or not last:
                last=now
                print(f"{now:.1f}s {count:,} / {len(tasks)*len(NAMES):,} committed nation trials",flush=True)
    db.close()
    record=dict(seconds=round(perf_counter()-start,3),workers=workers,prior=sum(done.values()),complete=count,total=len(tasks)*len(NAMES))
    with (folder/'runs.jsonl').open('a',encoding='utf8') as out:print(json.dumps(record),file=out)
    print(record,flush=True)

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--game",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,default=max(1,min(14,(os.cpu_count() or 2)//2)))
    p.add_argument("--blocks",type=int,help="Run this many remaining blocks, then checkpoint")
    opt=p.parse_args()
    run(opt.game,opt.out,opt.workers,opt.blocks)
