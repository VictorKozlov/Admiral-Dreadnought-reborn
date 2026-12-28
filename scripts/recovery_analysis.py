"""Verify EXP-15, then compare paired choices without inventing a sampling distribution."""
from array import array
from collections import Counter
from itertools import product
from math import fsum
from pathlib import Path
from statistics import median

from campaign.config import check, read
from campaign.fleet import single
from scripts import recovery_sweep as grid

REFERENCE = "d929c6feb9f934b3d4b9e4fe5d5121e48d37424fa5b967c5d87bccb9e8c99905"
PHYSICAL = ("start_cash","jan_cash","feb_cash","jan_capacity","feb_capacity","capacity","minimum_capacity",
            "loss_income","below_full_months","loss_bill_months","first_shortfall","first_recovery","first_bill")
FUNDS = ("cash","research","training")
STRATA = ("cut_cut","cut_raise","raise_cut","raise_raise","one_zero","hold")


def validate_receipt(key,v):
    """Independent consequences of a full January opening and three final zero orders."""
    y,a,b,m = key
    j,c = v["jan_capacity"],v["capacity"]
    check(v["start_cash"]==grid.opening(y)["opening"]["cash"] and
          0<=j<=2 and 0<=c==v["feb_capacity"]<=2 and
          v["minimum_capacity"]==min(1,j,c),"Wrong opening, coverage or capacity minimum")
    check((j>1)-(j<1)==(a>0)-(a<0) and (c>j)-(c<j)==(b>0)-(b<0),"Wrong order direction")
    under1,under2 = j<1,c<1
    short = 1 if under1 else 2 if under2 else 0
    recovered = 2 if under1 and not under2 else 0
    billed = (3 if under1 else 4) if under2 else 0
    check(v["first_shortfall"]==short and v["first_recovery"]==recovered
          and v["below_full_months"]==under1+3*under2 and v["first_bill"]==billed
          and v["loss_bill_months"]==(6-billed if billed else 0),
          "Shortfall, recovery or invoice chronology mismatch")
    # c > .8 throughout this specific grid. Repeatedly pricing the same shortfall
    # preserves one 10% stock increment. Coverage clears it before June.
    check(min(j,c)>.8 and v["loss_income"]==(single(.1) if under2 else 0),"Unexpected stored loss")
    check(min(v[k] for k in ("budget","research","training","shipping","expenses","loss_bill","annual"))>=0
          and fsum(v[k] for k in ("research","training","shipping","loss_bill"))<=v["expenses"]+.001,
          "Impossible spending")
    check((not under2 and all(v[k]==0 for k in ("loss_bill","net_drag","mean_state_drag","budget_drag")))
          or (under2 and v["loss_bill"]>0 and v["net_drag"]>0 and v["mean_state_drag"]>0
              and v["budget_drag"]>0),"Unexpected loss channel")
    check((v["minimum_cash"]<0)==(v["first_negative"]>0)
          and ((v["first_negative"]==1)==(v["jan_cash"]<0))
          and ((v["first_negative"]==2)==(v["jan_cash"]>=0 and v["feb_cash"]<0))
          and (v["deficit_months"] or (v["start_cash"]==v["minimum_cash"]<=v["jan_cash"]<=v["feb_cash"]<=v["cash"])),
          "Impossible cash milestones")
    # Bound one rounding per monthly net and one per cash addition. Absolute
    # net flows cannot exceed the sum of nonnegative allocations and expenses.
    scale = v["budget"]+v["expenses"]
    error = 2**-24
    check(abs(v["net"]-v["credit"])<=error*scale+.001 and
          abs(v["cash"]-v["start_cash"]-v["credit"])<=
          grid.MONTHS*error*(v["start_cash"]+scale)*(1+error)**(grid.MONTHS+1)+.001,
          "Cash exceeds the rounding envelope")


def collect(folder,levels=grid.LEVELS):
    """Public release requires the pre-pinned full result, even if a manifest was replaced."""
    grid.validate_levels(levels)
    release = levels==grid.LEVELS
    folder = Path(folder)
    if release:
        check(read(folder/"run.json")["sha256"]==REFERENCE,"Unregistered full grid")
    panels = {(y,m):{k:array("d") for k in grid.METRICS} for y,m in product(grid.YEARS,grid.MODELS)}
    tested = 0
    count = 0
    points = {-100,-25,-1,0,1,25,26,100}
    for key,v in grid.verified_rows(folder,levels):
        y,a,b,m = key
        validate_receipt(key,v)
        if m=="installed":
            installed = v
        elif m.startswith("cap"):
            check(all(v[k]==installed[k] for k in PHYSICAL),"Cap changed physical recovery or early cash")
            if not installed["first_bill"]:
                check(v==installed,"Inactive cap changed healthy orders")
        if a in points and b in points:
            check(tuple(v[k] for k in grid.METRICS)==grid.cell(*key)[4:],"Failed sampled recomputation")
            tested += 1
        for k,col in panels[y,m].items():
            col.append(v[k])
        count += 1
    check(count==len(panels)*len(levels)**2 and tested==len(panels)*len(points.intersection(levels))**2,
          "Missing arms or sentinels")
    return panels,dict(paths=count,settlements=count*grid.MONTHS,recomputed=tested,
                       cap_pairs=2*len(levels)**2*len(grid.balance.SLOPES))


def stratum(a,b):
    if not a or not b:
        return "one_zero" if a or b else "hold"
    return ("cut" if a<0 else "raise")+"_"+("cut" if b<0 else "raise")


def delta(p,q,i,j,k):
    return p[k][i]-q[k][j]


def benchmark(p,hold,i):
    d,r,t = (delta(p,p,i,hold,k) for k in FUNDS)
    win = d>0
    restored = p["capacity"][i]>=p["capacity"][hold]
    joint = win and min(r,t)>=0 and restored
    combined = fsum((d,r,t))
    return dict(cash_win=win,cash_tie=d==0,cash_loss=d<0,exposed_win=win and not restored,
                lower_spending_win=win and min(r,t)<0,erased_win=win and combined<=0,
                exact_offset=win and combined==0,joint_win=joint,
                joint_after_dip=joint and p["minimum_capacity"][i]<1,
                joint_with_debt=joint and p["first_negative"][i]>0,
                joint_with_stored_loss=joint and p["loss_income"][i]>0,
                joint_low_feb_cash=joint and p["feb_cash"][i]<p["feb_cash"][hold],
                joint_low_jan_cash=joint and p["jan_cash"][i]<p["jan_cash"][hold],
                short=p["capacity"][i]<1,first_negative=p["first_negative"][i]>0,
                direct_bill=p["loss_bill"][i]>0,deficit=p["deficit_months"][i]>0)


def distribution(values):
    return dict(min=min(values),median=median(values),max=max(values))


def neighbors(p,levels,axis):
    n = len(levels)
    check(axis in ("jan","feb"),"Unknown neighboring order")
    step = n if axis=="jan" else 1
    pairs = [(i,i+step) for i in range(n*n-step) if axis=="jan" or (i+1)%n]
    check(len(pairs)==n*(n-1),"Wrapped or missing comparison")
    changes = [p["cash"][j]-p["cash"][i] for i,j in pairs]
    threshold = [(i,j) for i,j in pairs if p["capacity"][i]<1<=p["capacity"][j]]
    hidden = [(i,j) for i,j in threshold if min(p["capacity"][i],p["capacity"][j])>.995
              and max(p["capacity"][i],p["capacity"][j])<1.005]
    def trace(i,j):
        return dict(jan=levels[i//n],feb=levels[i%n],new_jan=levels[j//n],new_feb=levels[j%n],
                    delta_cash=p["cash"][j]-p["cash"][i],before_capacity=p["capacity"][i],after_capacity=p["capacity"][j])
    return dict(pairs=len(pairs),larger=sum(d>0 for d in changes),ties=changes.count(0.),
                smaller=sum(d<0 for d in changes),cash=distribution(changes),
                crossings=len(threshold),both_display_full=len(hidden),
                crossings_positive=sum(p["cash"][j]>p["cash"][i] for i,j in threshold),
                biggest=trace(*pairs[changes.index(max(changes))]),
                smallest=trace(*pairs[changes.index(min(changes))]))


def summarize(panels,levels=grid.LEVELS):
    """Each distribution is over the tested decisions at one opening, never over people."""
    n = len(levels)
    zero = levels.index(0)*(n+1)
    choices = list(product(levels,repeat=2))
    report = {}
    for year in grid.YEARS:
        source = panels[year,"installed"]
        prior = [benchmark(source,zero,i) for i in range(n*n)]
        group = {}
        for model in grid.MODELS:
            p = panels[year,model]
            check(all(len(column)==n*n for column in p.values()),"Incomplete arm")
            counts = {k:Counter() for k in (*STRATA,"all","inclusive_recovery")}
            paired = Counter()
            gains = []
            candidates = []
            for i,(a,b) in enumerate(choices):
                flags = benchmark(p,zero,i)
                for k in ("all",stratum(a,b))+(("inclusive_recovery",) if a<=0<=b else ()):
                    counts[k].update(dict(cases=1,**{f:int(v) for f,v in flags.items()}))
                if flags["joint_win"]:
                    candidates.append(i)
                gain = p["cash"][i]-source["cash"][i]
                gains.append(gain)
                paired.update(dict(cases=1,more_cash=gain>0,same_cash=gain==0,less_cash=gain<0,
                    less_research=p["research"][i]<source["research"][i],
                    less_training=p["training"][i]<source["training"][i],
                    new_negative=flags["first_negative"] and not prior[i]["first_negative"],
                    new_joint_win=flags["joint_win"] and not prior[i]["joint_win"],
                    lost_joint_win=not flags["joint_win"] and prior[i]["joint_win"],
                    gained_cash_win=flags["cash_win"] and not prior[i]["cash_win"],
                    lost_cash_win=not flags["cash_win"] and prior[i]["cash_win"],
                    changed_coverage=flags["short"]!=prior[i]["short"]))
            check(sum(counts[k]["cases"] for k in STRATA)==counts["all"]["cases"]==n*n,
                  "Overlapping or missing strata")
            def point(i):
                a,b = choices[i]
                return dict(jan=a,feb=b,cash=p["cash"][i],capacity=p["capacity"][i],
                            vs_hold={k:p[k][i]-p[k][zero] for k in (*FUNDS,"budget","shipping","loss_bill")})
            group[model] = dict(hold=point(zero),vs_hold=counts,
                vs_installed=dict(paired,cash=distribution(gains)),neighbors={
                    axis:neighbors(p,levels,axis) for axis in ("jan","feb")},
                cash=distribution(p["cash"]),best_cash=point(max(range(n*n),key=p["cash"].__getitem__)),
                best_joint=point(max(candidates,key=p["cash"].__getitem__)) if candidates else None)
        report[str(year)] = group
    return report
