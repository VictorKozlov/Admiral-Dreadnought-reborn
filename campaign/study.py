"""Audit and summarize an immutable sweep. No game reads unless --game requests serial checks."""
from pathlib import Path
from argparse import ArgumentParser
import sqlite3,json,math,statistics,csv,os
from itertools import product
from collections import defaultdict
from . import sweep,evidence,engine

def require(value,label):
    if not value:raise ValueError(label)

def load(root):
    db=sqlite3.connect((root/'campaigns.sqlite').resolve().as_uri()+'?mode=ro',uri=True,timeout=60)
    db.row_factory=sqlite3.Row
    meta=json.loads((root/'design.json').read_text())
    require(json.loads(db.execute("select spec from provenance").fetchone()[0])==meta,"Different design")
    return db,meta

def audit(db,meta,root,game=None):
    def val(q):return db.execute(q).fetchone()[0]
    def none(q):
        bad=db.execute(q).fetchone()
        require(bad is None,f"Bad or missing observations in {q} {tuple(bad) if bad else ''}")
    require(val("pragma integrity_check")=="ok","SQLite integrity")
    require(meta["verified_game_replay"] is False and meta["save_inputs"]==0,"Unexpected sources")
    require(meta["months"]==60 and len(meta["nations"])==10,"Unexpected dimensions")
    require(meta["model"]==sweep.source_id(),"Simulator files differ")
    if meta["sweep"]!=evidence.fingerprint(sweep.__file__):
        require(meta["sweep"]==evidence.fingerprint(root/'executed_sweep.py'),"Original sweep code missing")
    expected={}
    for panel,axes in meta['axes'].items():
        for i,seq in enumerate(product(*axes.values())):
            a=dict(zip(axes,seq))
            expected[panel,i]=tuple(a.get(k) for k in sweep.BASE[3:])
    require(len(expected)==24768,"Expected 24,768 distinct worlds")
    names=set(meta["nations"])
    count=0
    for row in db.execute("select "+','.join(sweep.BASE)+" from trials"):
        require(row[2] in names and expected[row[0],row[1]]==tuple(row)[3:],"Incorrect grid coordinates")
        count+=1
    require(count==len(expected)*len(names)==val('select sum(cases) from blocks'),"Incomplete matrix")
    require(val('select count(*) from annual')==count*5,"Incomplete annual data")
    none("select 1 from annual where anniv not between 1 and 5 or cash is null or exposure not between 0 and 12 or research_paid is null limit 1")
    none("""select a.panel,a.run,a.nation from annual a left join trials t using(panel,run,nation)
      group by a.panel,a.run,a.nation having count(*)<>5 or t.cash is null or sum(a.exposure)<>t.negative
      or abs(sum(a.research_paid)-t.research_paid)>.01 or max(case when anniv=5 then a.cash end)<>t.cash
      or max(a.deliveries)<>t.deliveries limit 1""")
    none("""select panel,run,nation from trials where open_budget<=0 or cash is null or low is null
      or expense is null or budget is null or negative not between 0 and 60 or research_zero not between 0 and 60
      or (first_red is null)<>(negative=0) or (first_delivery is null)<>(deliveries=0)
      or (negative>0)<>(low<-.01) or (panel='policy' and (operating is null or deliveries not between 0 and 2))
      or (panel='strategy' and operating is not null) limit 1""")
    delta=val("select max(abs(open_cash+budget-expense-cash)) from trials")
    require(delta<=.01,"Balance mismatch")
    none("""select a.run,a.nation from trials a join trials b on b.panel=a.panel and b.nation=a.nation and b.run=a.run+1
     where a.panel='policy' and a.rule='reference' and (a.open_cash!=b.open_cash or a.open_budget!=b.open_budget
      or (a.load<1 and (a.cash<>b.cash or a.deliveries<>b.deliveries or a.research_paid<>b.research_paid))) limit 1""")
    none("""select year,seed,human from trials where panel='strategy' and nation=human group by year,seed,human
     having count(*)!=8 or min(cash)<>max(cash) limit 1""")
    none("""select panel,run,nation from trials where panel='policy' and
        (orders is null or orders<0 or (load>1)<>(overloaded>0)) limit 1""")
    replay=0
    if game:
        sweep.setup(game)
        require(sweep.NAMES==meta['nations'],"Power mismatch")
        proof={(r[0],r[1]):r[2] for r in db.execute('select * from proof')}
        for p,i,a in sweep.jobs(sweep.NAMES):
            if (p,i) not in proof:continue
            rows,years,h=sweep.evaluate((p,i,a))
            require(h==proof[p,i],"Serial and parallel ledgers differ")
            for table,values,keys in (('trials',rows,'nation'),('annual',years,'nation,anniv')):
                stored=db.execute(f'select * from {table} where panel=? and run=? order by {keys}',(p,i))
                require([tuple(r) for r in stored]==[tuple(r) for r in values],"Serial record mismatch")
            replay+=1
        require(replay==len(proof) and replay>=50,"Too few replay checks")
    return dict(worlds=len(expected),trials=count,annual=count*5,months=count*60,unmatched=0,
        below_capacity_pairs=val("select count(*) from trials where panel='policy' and load<1 and rule='reference'"),
        maximum_cash_residual=delta,serial_worlds_matched=replay,
        details="Complete factorial grids. Primary keys and full coordinate enumeration checked. No gameplay outcomes.")

def groups(db,cols,extra="1"):
    sql=f"""select {cols},count(*) n, sum(negative>0) red_count,100.*avg(negative>0) red,
     avg(negative) months_red,100.*avg(cash<-.01) ends_red,100.*avg(deliveries=2) two,
     100.*avg(research_zero>0) gap,avg(research_zero) months_gap,
     100.*avg(negative=0 and deliveries=2 and research_zero=0) success,
     100.*avg(research_paid/budget) research_share,avg(low/open_budget) low_ratio,
     avg(fleet/open_budget) cost_ratio,avg(first_delivery) first_ship,
     avg(rejected) rejections,avg(overloaded) overload_months
     from trials where panel='policy' and {extra} group by {cols} order by {cols}"""
    return [dict(r) for r in db.execute(sql)]

def quant(v,p):
    x=(len(v)-1)*p
    return v[int(x)]+(v[math.ceil(x)]-v[int(x)])*(x-int(x))

def contrasts(db):
    # The factorial ordering is fixed. Verify keys before comparing one treatment at a time.
    result=[]
    for change,offset,where in [('gradual',1,"a.rule='reference'"),('buffer',2,"a.policy='fixed'")]:
        d=defaultdict(list)
        sql=f"""select a.load,a.policy,a.rule,a.negative,b.negative,a.research_zero,b.research_zero,
         a.deliveries,b.deliveries,(b.cash-a.cash)/a.open_budget,(b.fleet-a.fleet)/a.open_budget,
         100*(b.research_paid-a.research_paid)/a.budget,b.first_delivery-a.first_delivery,
         a.open_budget=b.open_budget and a.seed=b.seed and a.year=b.year and a.shock=b.shock
         and a.pressure=b.pressure and a.load=b.load and a.transport=b.transport and a.research=b.research
         and {("a.rule!=b.rule and a.policy=b.policy" if offset==1 else "a.policy!=b.policy and a.rule=b.rule")}
         from trials a join trials b on b.panel=a.panel and b.nation=a.nation and b.run=a.run+{offset}
         where a.panel='policy' and {where}"""
        for r in db.execute(sql):
            require(r[-1],"Unmatched treatment")
            ctrl=r[1] if offset==1 else r[2]
            for load in (r[0],"all"):
                d[ctrl,load].append(tuple(r[3:-1]))
        for (ctrl,load),pairs in d.items():
            n=len(pairs)
            money=sorted(r[6] for r in pairs)
            result.append(dict(change=change,held=ctrl,load=load,n=n,
               rescued=sum(r[0]>0 and r[1]==0 for r in pairs),harmed=sum(r[0]==0 and r[1]>0 for r in pairs),
               red_pp=100*sum((r[1]>0)-(r[0]>0) for r in pairs)/n,
               gap_pp=100*sum((r[3]>0)-(r[2]>0) for r in pairs)/n,
               two_pp=100*sum((r[5]==2)-(r[4]==2) for r in pairs)/n,
               p10_cash=quant(money,.10),median_cash=quant(money,.50),p90_cash=quant(money,.90),
               mean_cost=statistics.mean(r[7] for r in pairs),research_pp=statistics.mean(r[8] for r in pairs),
               months_first=statistics.mean(r[9] for r in pairs if r[9] is not None)))
    return result

def summarize(db):
    out={}
    for k,cols in [('arms','policy,rule'),('capacity','load,policy,rule'),('shocks','shock,policy,rule'),
              ('nations','nation,policy,rule'),('starts','year,policy,rule'),('bill','pressure,policy,rule'),
              ('stability','seed,policy,rule'),('controls','research,transport,policy,rule'),
              ('nation_year','nation,year,policy,rule'),('play','nation,year,pressure,policy,rule'),
              ('mechanism','pressure,load,shock,policy,rule')]:
        out[k]=groups(db,cols)
    out['pairs']=contrasts(db)
    out['annual']=[dict(r) for r in db.execute("""select policy,rule,anniv,count(*) n,
        100.*avg(a.exposure>0) red,100.*avg(a.cash<-.01) ends_red,100.*avg(a.deliveries=2) two,
        avg(a.cash/t.open_budget) cash_ratio from annual a join trials t using(panel,run,nation)
        where t.panel='policy' group by policy,rule,anniv order by policy,rule,anniv""")]
    out['ai']=[dict(r) for r in db.execute("""select difficulty,ai,count(*) n,100.*avg(negative>0) red,
        100.*avg(cash<-.01) ends_red,100.*avg(research_paid/budget) research_share,
        avg(yard_projects) expansions,avg(cash/open_budget) cash_ratio,
        100.*avg(transport_bill/budget) transport_share from trials
        where panel='strategy' and nation<>human group by difficulty,ai order by
        case difficulty when 'easy' then 1 when 'normal' then 2 when 'hard' then 3 else 4 end,ai""")]
    # Choose a candidate only on the first two opening draws. Evaluate it on the unused third draw.
    out['screen']=groups(db,'pressure,research,transport,policy,rule','seed<>811')
    out['check']=groups(db,'pressure,research,transport,policy,rule','seed=811')
    out['candidates']=[]
    for price in (.2,.4,.6):
        for rule in ('reference','gradual'):
            eligible=[r for r in out['screen'] if r['pressure']==price and r['rule']==rule]
            best=max(eligible,key=lambda r:(r['success'],r['research_share'],-r['red']))
            cols=('pressure','policy','rule','research','transport')
            tested=next(r for r in out['check'] if all(r[k]==best[k] for k in cols))
            out['candidates'].append(dict(**{k:best[k] for k in cols},selection=best['success'],
                check=tested['success'],selection_n=best['n'],check_n=tested['n'],gap=tested['gap'],
                research_share=tested['research_share'],red=tested['red'],two=tested['two']))
    return out

def main(root,game=None):
    db,meta=load(root)
    checked=audit(db,meta,root,game)
    print(checked,flush=True)
    stats=summarize(db)
    db.close()
    result=root/('analysis' if game else 'offline-analysis')
    result.mkdir(exist_ok=True)
    (result/'audit.json').write_text(json.dumps(checked,indent=2),encoding='utf8')
    for name,values in stats.items():
        with (result/(name+'.csv')).open("w",newline="",encoding='utf8') as stream:
            w=csv.DictWriter(stream,list(values[0]))
            w.writeheader()
            w.writerows(values)
    print(len(stats),'slices',sum(map(len,stats.values())),'groups')

if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--game',type=Path)
    args=cli.parse_args()
    main(args.folder,args.game)
