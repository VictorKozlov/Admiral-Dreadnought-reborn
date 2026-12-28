"""PERF-04. Synthetic schedules exercise the accounting, never the game speed."""
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tests.test_construction_trace import Trace
from tools import design_profile as dp
from tools.capture_turns import SEQUENCE,parse_blocks


def measure(x,april=False):
    cols = dp.trace.COLUMNS
    text = "\n".join(["\t".join(cols),*["\t".join(str(r[k]) for k in cols) for r in x.rows]])
    path = Path("slices.tsv")
    with patch.object(dp.trace.verify,"checked_file",return_value=path), \
         patch.object(Path,"open",return_value=StringIO(text)):
        if april:
            return dp.april(path,x.meta,x.side,x.notice,x.block)
        return dp.simulate(path,x.side,x.block,1000000)


class Schedule(Trace):
    """Retry counts are injected. Fixture nation order, durations and edges are invented."""
    def __init__(self,retries,exhausted=False,pause=10000):
        self.rows,self.stack,self.markers,self.serials = [],[],[],{}
        self.tick,self.frame,self.serial = 1000,20,0
        self.scope("Turn",state=0,nxt=19)
        before = self.rows[-1]["stop"]
        self.scope("Turn",state=19,nxt=20)
        for i,country in enumerate("austria britain china france italy japan russia spain usa".split()):
            self.scope("Turn",state=21 if i else 20,nxt=21)
            self.scope("Manage",country,0,1)
            work = i<len(retries)
            self.scope("GenerateDesigns",country,0,1 if work else -1)
            if work:
                self.scope("GenerateShip",country,0,1,limit=0,flags=1)
                self.markers[-1]["after_limit"] = 4
                self.tick += pause
                self.frame += 1
                for attempt in range(retries[i]+1):
                    path = [1,2,3,4,5,6,7,8,10,11]
                    fail = exhausted and i==0 and attempt==retries[i]
                    path += [1] if attempt<retries[i] else [-1] if fail else [12,13,14,15,18,19,20,-1]
                    for state,nxt in zip(path,path[1:]):
                        with self.call("GenerateShip",country,state,nxt,flags=1,limit=4,
                                       attempt=attempt,advance=nxt==1 or (fail and nxt==-1)):
                            self.markers[-1]["after_limit"] = 4
                            if state==1:
                                with self.call("Model",flags=1):
                                    self.scope("Clone")
                        if state==1:
                            self.scope("Parts",country,0,-1)
                self.scope("GenerateDesigns",country,1,-1,advance=True)
            self.scope("Manage",country,1,-1)
        self.scope("Turn",state=21,nxt=22)
        duration = (self.rows[-1]["start"]-before+999)//1000
        self.rows[-1]["reported"] += duration
        self.scope("Turn",state=22,nxt=-1)
        self.side = dict(rows=self.markers)
        lines = ["--- game start, version:1.7.0.0 Live ---","[NextTurn]: Date: 04/01/1892"]
        lines.extend(f"{k}: {duration if k=='ManageFleet' else 1}ms" for k in SEQUENCE)
        self.block, = parse_blocks([*lines,f"Total: {duration+len(SEQUENCE)-1}ms"])


class Attribution(TestCase):
    def test_three_shapes(self):
        for vector,exhausted in (([3,1,0,0,0,0,0],True),([0,0,0],False),([3],True),([],False)):
            r = measure(Schedule(vector,exhausted))
            self.assertEqual((r["starts"],r["retry_min"],r["at_limit"]),(len(vector),sum(vector),int(exhausted)))
            self.assertEqual(r["source"],"simulation")
            self.assertFalse(r["performance_credit"])
            self.assertEqual(len(r["nations"]),9)
            self.assertEqual(sum(r["managed_ticks"].values())+r["other_ticks"]+r["gap_ticks"],r["span_ticks"])
            self.assertEqual(r["managed_ticks"]["repeat"]>0,bool(sum(vector)))
            self.assertEqual(r["managed_ticks"]["first"]>0,bool(vector))
            self.assertEqual(r["managed_ticks"]["unresolved"],0)

    def test_nested_work_and_sibling_roots(self):
        x = Schedule([1])
        data = measure(x)["nations"]["austria"]["costs"]
        by_key = {(r["stage"],r["operation"]):r for r in data}
        for stage in ("first","repeat"):
            self.assertEqual(by_key[stage,"Clone"]["ticks"],1100)
            self.assertEqual(by_key[stage,"Model"]["ticks"],1200)
            self.assertEqual(by_key[stage,"Model"]["cpu_100ns"],6000)
            self.assertEqual(by_key[stage,"Model"]["managed_bytes"],1200)
        self.assertEqual(by_key["outside","Parts"]["calls"],2)
        self.assertNotIn(("repeat","Parts"),by_key)

    def test_long_suspensions_only_change_gaps(self):
        a,b = (measure(Schedule([3,0],True,pause=p)) for p in (10000,10000000))
        self.assertEqual(a["managed_ticks"],b["managed_ticks"])
        self.assertEqual(b["gap_ticks"]-a["gap_ticks"],19980000)

    def test_immediate_search_and_missing_start_are_unresolved(self):
        for flag,state in ((0,0),(1,9)):
            group = [dict(id=1,kind="GenerateShip",attempt=0,limit=4,state=state,flags=flag,
                          next=-1,after_attempt=2)]
            self.assertEqual(dp._attempts({1:group}),{1:"unresolved"})

    def test_retry_grid_keeps_first_attempt_cost_fixed(self):
        from itertools import product
        reference = measure(Schedule([0,0,0]))["managed_ticks"]
        # A retry truncates the first path at state 11. Two schedules with
        # the same number of truncated first paths must agree on their cost.
        first = {}
        for vector in product(range(4),repeat=3):
            data = measure(Schedule(vector,pause=(1+sum(vector))*1000))
            totals = data["managed_ticks"]
            cut = sum(n>0 for n in vector)
            self.assertEqual(data["retry_min"],sum(vector))
            self.assertEqual(totals["first"],first.setdefault(cut,totals["first"]))
            self.assertEqual(totals["outside"]-reference["outside"],1100*sum(vector))
            self.assertEqual(sum(totals.values())+data["gap_ticks"]+data["other_ticks"],data["span_ticks"])
        self.assertGreater(first[0],first[3])

    def test_counter_jump_has_no_unique_attempt(self):
        group = [dict(id=1,kind="GenerateShip",attempt=0,limit=4,state=1,flags=1,next=2,after_attempt=2),
                 dict(id=2,kind="GenerateShip",attempt=2,limit=4,state=2,flags=1,next=3,after_attempt=2)]
        self.assertEqual(dp._attempts({1:group}),{1:"unresolved",2:"unresolved"})

    def test_wrong_nation_and_wrong_timebase(self):
        x = Schedule([1])
        x.row("GenerateShip")["nation"]="usa"
        with self.assertRaises(ValueError):
            measure(x)
        x = Schedule([])
        x.row("Turn",11)["reported"]+=10
        with self.assertRaises(ValueError):
            measure(x)

    def test_april_gate_stays_separate(self):
        x = Trace()
        r = measure(x,True)
        self.assertEqual(r["source"],"april-diagnostic")
        self.assertFalse(r["performance_credit"])
        self.assertEqual(r["retry_min"],1)
        with self.assertRaises(ValueError):
            measure(x)
        x.meta["year"] = 1890
        with self.assertRaises(ValueError):
            measure(x,True)
