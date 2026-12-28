"""PERF-04. Optimistic elapsed-time bounds on the observed turn sample only."""
from csv import DictReader
import json
from pathlib import Path
from statistics import median

from campaign.config import check

PHASES = ("ManageFleet_ms", "RefitShips_ms")
FACTORS = (1, 2, 4, 8, None)


def analyze(rows):
    """Scale one entire named phase, keeping every other measured millisecond fixed."""
    rows = list(rows)
    seen = set()
    sample = []
    for r in rows:
        n,t = int(r["start"]),int(r["month"])
        check(1<=n<=6 and 1<=t<=30 and (n,t) not in seen, "Invalid or repeated turn")
        seen.add((n,t))
        wall,total,a,b = [int(r[k]) for k in ("wall_ms","timer_ms",*PHASES)]
        check(wall>=total>=a+b and min(a,b)>=0 and total>0, "Phase containment required")
        sample.append((wall,a,b))
    check(sample, "Empty observations")
    def summary(group):
        if not group:
            return None
        baseline = sum(r[0] for r in group)
        def scenario(i,factor):
            waits = sorted(r[0]-r[i]+(0 if factor is None else r[i]/factor) for r in group)
            return dict(factor=factor,total_ms=sum(waits),saved_ms=baseline-sum(waits),
                        median_ms=median(waits),maximum_ms=waits[-1],
                        ten_seconds_or_more=sum(t>=10000 for t in waits))
        return dict(turns=len(group),wall_ms=baseline,
                    **{k:[scenario(i,f) for f in FACTORS] for i,k in enumerate(PHASES,1)})
    return dict(observational=True,measured_speedup=None,all_turns=summary(sample),
                slow=summary([r for r in sample if r[0]>=10000]),
                early=summary([s for r,s in zip(rows,sample) if int(r["month"])<=15]))


def study():
    with (Path(__file__).resolve().parents[1]/"research/mode-turns.csv").open(encoding="utf8",newline="") as f:
        return analyze(DictReader(f))


if __name__=="__main__":
    print(json.dumps(study(),allow_nan=False,indent=2))
