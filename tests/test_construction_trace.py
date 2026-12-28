"""PERF-13. Artificial one-turn schedules with and without a generated design."""
from contextlib import contextmanager
from io import StringIO
import os
from pathlib import Path
from unittest import TestCase, main, skipUnless
from unittest.mock import patch

from tools import construction_trace as visitor
from tools.capture_turns import SEQUENCE, parse_blocks


class Trace:
    def __init__(self,search=True):
        self.rows,self.stack,self.markers,self.serials = [],[],[],{}
        self.tick,self.frame = 1000,20
        self.serial = 0
        self.scope("Turn",state=0,nxt=19)
        before = self.rows[-1]["stop"]
        self.scope("Turn",state=19,nxt=20)
        for i,owner in enumerate(sorted(visitor.OPPONENTS)):
            self.scope("Turn",state=21 if i else 20,nxt=21)
            with self.call("Manage",owner,0,1):
                self.scope("DeleteDesigns",owner)
            heavy = search and owner=="usa"
            with self.call("GenerateDesigns",owner,0,1 if heavy else -1):
                self.scope("Shared",owner,boolean=int(not heavy))
            if heavy:
                self.scope("Create",owner,0,1)
                self.scope("GenerateShip",owner,0,1,limit=0,flags=1)
                self.frame += 1
                self.tick += 8000
                for attempt in (0, 1):
                    path = [1,2,3,4,5,6,7,8,10,11]
                    path += [1] if not attempt else [12,13,14,15,18,19,20,-1]
                    for state, target in zip(path, path[1:]):
                        with self.call("GenerateShip", owner, state, target, flags=1,
                                       attempt=attempt, advance=target==1):
                            if not attempt and state==1:
                                with self.call("Model",flags=1):
                                    self.scope("Clone")
                self.scope("Create",owner,1,-1)
                self.scope("GenerateDesigns",owner,1,-1)
            with self.call("Manage",owner,1,-1):
                self.scope("Build",owner)
                self.scope("BuildSubs",owner)
        self.scope("Turn",state=21,nxt=22)
        self.lower = self.rows[-1]["start"]-before
        duration = (self.lower+999)//1000
        self.rows[-1]["reported"] += duration
        self.scope("Turn",state=22,nxt=24)
        self.rows[-1]["reported"] += duration
        with self.call("Turn",state=24):
            root = self.rows[-1]
            self.scope("Save")
            save = self.rows[-1]
        total = len(SEQUENCE)-1+duration
        root["reported"] = total
        self.meta = dict(schema=1,build=20510515,split="instrumented-construction-only",mode="notice",
                         frequency=1000000,count=len(self.rows),dropped=0,errors=0,off_thread=0,
                         depth=0,complete=True,index=2,year=1920,from_turn=3,to_turn=4,
                         read_bytes=1,write_bytes=0,capture_ticks=self.tick+5000)
        self.side = dict(schema=1,capture_frame=self.frame+1,capture_ticks=self.tick+2000,
                         map_ready=True,rows=self.markers)
        self.notice = dict(schema=2,root=root["id"],frame=self.frame,total=total,kind="construction-quiet",
                           ticks=dict(Save=save["start"]-2,Saved=save["stop"]+2,Timer=root["stop"]-2))
        lines = ["--- game start, version:1.7.0.0 Live ---","[NextTurn]: Date: 04/01/1920"]
        lines.extend(f"{k}: {duration if k=='ManageFleet' else 1}ms" for k in SEQUENCE)
        self.block, = parse_blocks([*lines,f"Total: {total}ms"])

    def scope(self,*args,**kwargs):
        with self.call(*args,**kwargs):
            pass

    @contextmanager
    def call(self,kind,nation="-",state=-1,nxt=-1,*,boolean=-1,flags=0,attempt=0,limit=3,advance=False):
        i = len(self.rows)+1
        self.tick += 100
        r = dict(id=i,parent=self.stack[-1] if self.stack else 0,kind=kind,nation=nation,state=state,next=nxt,
                 result=int(nxt>0) if state>=0 else boolean,reported=12 if kind=="Turn" else -1,
                 flags=flags,attempt=attempt if kind in ("GenerateShip","GenerateDesigns","Create") else -1,
                 limit=limit if kind=="GenerateShip" else -1,start=self.tick,frame0=self.frame,
                 cpu0=self.tick*5,bytes0=self.tick)
        self.rows.append(r)
        if kind in ("GenerateShip","GenerateDesigns","Manage","Create"):
            if state==0:
                self.serial += 1
                self.serials[kind] = self.serial
            self.markers.append(dict(id=i,series=self.serials[kind],
                ship_type="bb" if kind in ("GenerateShip","Create") else "-",
                after_attempt=r["attempt"]+int(advance),after_limit=3 if kind=="GenerateShip" else -1))
        self.stack.append(i)
        self.tick += 1000
        yield
        self.tick += 100
        self.stack.pop()
        r.update(stop=self.tick,frame1=self.frame,cpu1=self.tick*5,bytes1=self.tick)

    def row(self,kind,n=0):
        return [r for r in self.rows if r["kind"]==kind][n]

    def marker(self,kind,n=0):
        i = self.row(kind,n)["id"]
        return next(r for r in self.markers if r["id"]==i)

    def run(self,change=lambda s:s):
        header = "\t".join(visitor.COLUMNS)
        text = "\n".join([header,*["\t".join(str(r[k]) for k in visitor.COLUMNS) for r in self.rows]])
        path = Path("slices.tsv")
        with patch.object(visitor.verify,"checked_file",return_value=path), \
             patch.object(Path,"open",return_value=StringIO(change(text))):
            return visitor.reduce(path,self.meta,self.side,self.notice,self.block)


class ConstructionTrace(TestCase):
    @skipUnless(os.environ.get("ADMIRAL_GAME"), "Optional installed data")
    def test_installed_successors(self):
        from tools.construction_routes import verify
        result = verify(os.environ["ADMIRAL_GAME"])
        self.assertEqual(result["scheduling_cases"], 42)
        self.assertEqual(result["wait"][19], [20])
        self.assertEqual(result["immediate"], [-1, 9])

    def test_immediate_mode_can_yield_parts_but_cannot_jump_to_hull(self):
        row = dict(Trace().row("GenerateShip"), flags=0, state=0, next=9)
        visitor._validate_row(row)
        visitor._validate_row(dict(row, state=9, next=-1, result=0))
        for target in (1, 4, 19):
            with self.assertRaisesRegex(ValueError,"Unreachable"):
                visitor._validate_row(dict(row, next=target))

    def test_exact_windows_and_yield_censorship(self):
        x = Trace()
        summary = x.run()
        group = summary["manage"]
        self.assertEqual(len(summary["players"]),9)
        self.assertEqual(group["reported_delta_ms"],group["timer_ms"])
        self.assertEqual(group["lower_ms"],x.lower/1000)
        self.assertAlmostEqual(group["observed_ms"]+group["gaps_ms"],group["lower_ms"])
        self.assertAlmostEqual(group["attributed_ms"],sum(p["observed_ms"] for p in summary["players"]))
        self.assertAlmostEqual(group["observed_unattributed_ms"],group["by_kind"]["Turn"]["exclusive_ms"])
        self.assertAlmostEqual(group["observed_ms"],sum(m["exclusive_ms"] for m in group["by_kind"].values()))
        self.assertAlmostEqual(group["gaps"]["by_frame"]["frame_advanced"]["ms"],8.1)
        self.assertAlmostEqual(group["gaps"]["by_exit"]["yield_then_resume"]["ms"],10.9)
        self.assertEqual(group["gaps"]["by_exit"]["yield_then_resume"]["count"],29)
        self.assertAlmostEqual(group["observed_thread_cpu_ms"]+group["gaps"]["total"]["thread_cpu_ms"],x.lower/2000)
        self.assertEqual(group["observed_dotnet_bytes"]+group["gaps"]["total"]["dotnet_bytes"],x.lower)
        self.assertEqual(group["by_kind"]["Shared"]["returned_true"],8)
        self.assertEqual(group["by_kind"]["Shared"]["yields"],0)
        self.assertIsNone(summary["timing_overhead_ms"])
        self.assertIsNone(summary["click_to_control_ms"])

    def test_nested_calls_and_attempts(self):
        result = Trace().run()
        g, = result["generators"]
        self.assertEqual((g["nation"],g["ship_type"],g["entries"]),("usa","bb",28))
        self.assertEqual((g["final_try"],g["limit"],g["retries_lower_bound"]),(1,3,1))
        self.assertEqual(g["observed_attempt_entries"],2)
        self.assertFalse(g["reached_limit"])
        self.assertIsNone(g["success"])
        self.assertEqual(g["nested"]["Model"]["directions"]["load"]["calls"],1)
        self.assertAlmostEqual(g["nested"]["Model"]["exclusive_ms"],1.2)
        self.assertAlmostEqual(g["nested"]["Clone"]["exclusive_ms"],1.1)
        self.assertAlmostEqual(g["exclusive_ms"],30.9)
        self.assertAlmostEqual(sum(row["exclusive_ms"] for row in g["by_edge"]),30.9)
        usa = next(p for p in result["players"] if p["nation"]=="usa")
        self.assertEqual(usa["generator_count"],1)
        self.assertEqual([s["kind"] for s in usa["searches"]],["GenerateDesigns","Create"])
        self.assertEqual(usa["searches"][1]["classes_observed"],["bb"])
        self.assertNotIn("series",str(result))

    def test_zero_search_and_unknown_type(self):
        x = Trace(False)
        x.side["map_ready"] = False
        x.notice["kind"] = "oil-close-only"
        result = x.run()
        self.assertEqual(result["generators"],[])
        self.assertFalse(result["map_ready"])
        x = Trace()
        for n in range(28):
            x.marker("GenerateShip",n)["ship_type"] = "-"
        x.marker("GenerateShip",-1)["after_attempt"] = 3
        g, = x.run()["generators"]
        self.assertEqual(g["ship_type"],"-")
        self.assertTrue(g["reached_limit"])
        self.assertIsNone(g["success"])

    def reject(self,fn):
        x = Trace()
        fn(x)
        with self.assertRaises(ValueError):
            x.run()

    def test_timer_and_proof_guards(self):
        for key,val in (("count",0),("to_turn",5),("year",1940),("mode","trace"),("complete",1),
                        ("errors",1),("off_thread",1),("depth",1),("dropped",True),("capture_ticks",1),
                        ("split","instrumented-timing-only"),("frequency",1)):
            with self.subTest(key=key):
                self.reject(lambda x:x.meta.update({key:val}))
        for mutation in (lambda x:x.side.update(map_ready=1),lambda x:x.side.update(capture_frame=1),
                         lambda x:x.notice.update(kind="oil-close-only"),lambda x:x.notice.update(root=1),
                         lambda x:x.notice["ticks"].update(Timer=1),lambda x:x.block.update(date="01/01/1920"),
                         lambda x:x.block.update(status="truncated"),lambda x:x.block.update(total_ms=1),
                         lambda x:x.row("Turn",0).update(reported=11),lambda x:x.row("Turn",-1).update(state=17),
                         lambda x:x.row("Save").update(parent=0)):
            self.reject(mutation)

    def test_splices_and_parent_counters(self):
        for kind in ("Create", "GenerateDesigns"):
            self.reject(lambda x: x.marker(kind, -2).update(after_attempt=999999))
        self.reject(lambda x: x.row("Create",1).update(flags=4))
        def splice(x):
            x.row("GenerateShip",0)["next"] = 19
            x.row("GenerateShip",1)["state"] = 19
        self.reject(splice)
        x = Trace()
        x.marker("GenerateDesigns", -2).update(after_attempt=3)
        x.row("GenerateDesigns", -1).update(attempt=3)
        # The parent may reset within a call, but never between paired samples.
        usa = next(p for p in x.run()["players"] if p["nation"]=="usa")
        self.assertEqual(usa["searches"][0]["counter_decreases"], 1)

    def test_owner_and_resume_guards(self):
        for mutation in (lambda x:x.markers.pop(),lambda x:x.markers.reverse(),
                         lambda x:x.marker("Manage").update(series=True),
                         lambda x:x.marker("GenerateShip").update(id=2),
                         lambda x:x.marker("Create").update(ship_type="unknown"),
                         lambda x:x.marker("GenerateShip",3).update(after_attempt=4),
                         lambda x:x.marker("GenerateShip",1).update(ship_type="cl"),
                         lambda x:x.marker("GenerateShip",0).update(after_limit=2),
                         lambda x:x.row("GenerateShip",2).update(state=3),
                         lambda x:x.row("Manage").update(nation="italy"),
                         lambda x:x.row("Manage",1).update(nation="usa"),
                         lambda x:x.row("Create").update(nation="-"),
                         lambda x:x.row("Build").update(nation="france"),
                         lambda x:x.row("GenerateShip",1).update(flags=4),
                         lambda x:x.row("GenerateDesigns").update(flags=16)):
            self.reject(mutation)

    def test_tree_and_numeric_guards(self):
        for mutation in (lambda x:x.row("Model").update(kind="unavailable"),
                         lambda x:x.row("Model").update(nation="usa"),lambda x:x.row("Model").update(flags=2),
                         lambda x:x.row("Clone").update(parent=0),lambda x:x.row("Clone").update(id=1),
                         lambda x:x.row("Model").update(start=0),lambda x:x.row("Model").update(stop=1),
                         lambda x:x.row("Clone").update(cpu0=0),lambda x:x.row("Clone").update(bytes1=-1),
                         lambda x:x.row("Clone").update(frame1=3000),lambda x:x.row("Shared").update(result=-1)):
            self.reject(mutation)
        for change in (lambda s:s.replace("frame1","frame0"),lambda s:s.replace("\t0\t","\t+0\t",1),
                       lambda s:s.replace("\t0\t","\t99999999999999999999\t",1),lambda s:s+"\n\n"):
            with self.assertRaises(ValueError):
                Trace().run(change)


if __name__=="__main__":
    main()
