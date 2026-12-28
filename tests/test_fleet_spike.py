"""Retrospective fleet diagnostics with small, entirely artificial store records."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from unittest import TestCase, main
from unittest.mock import patch
from uuid import UUID

from tools import fleet_spike as f


def uid(n):
    return str(UUID(int=n)).encode()


def sample(n,code,design=0):
    row = [None]*92
    row[1:6] = [uid(n),uid(design),b"bb",[[False,4]],[[1,2]]]
    row[6:9] = [0.,False,False]
    row[10] = b"demo" if n<=2 else b"model"
    row[15:18] = [1200.,1.,2.]
    row[43:45] = [0.,False]
    row[46] = False
    row[60] = b"Template" if n<=2 else b"Replacement"
    row[62] = b"usa"
    row[64] = [-45 if n<=2 else 4]
    row[66:75] = [code,0.,False,0. if n==3 else 100.,False,None,None,b"",b""]
    row[85] = 1.
    row[87] = False
    return row


def store(turn):
    result = [None]*35
    result[1:7] = [53,2,1920,b"simulation",[turn],[]]
    for country in sorted(f.OWNERS | {"bulgaria"}):
        p = [None]*60
        p[1:6] = [country.encode(),country=="italy",country!="italy",country in f.MAJORS,False]
        result[6].append(p)
    result[13] = [sample(1,7 if turn==4 else 0),sample(2,3,1)]
    if turn==4:
        result[13].extend((sample(3,0),sample(4,2,3)))
    result[14] = []
    result[26:28] = [False,1]
    result[32] = result[34] = 1
    return result


def log():
    lines = ["--- game start, version:1.7.0.0 Live ---","[OnEnterState]: World"]
    for month in range(1,5):
        if month==4:
            lines += ["[Ship] DeleteDesign Template, usa",
                      "for ship 'Replacement' tonnage 11 is out of bounds 1/10, clamped",
                      "failed to generate random ship of type 'bb', reason Weight Offset, hull 'model', try 1"]
        lines.append(f"[NextTurn]: Date: 0{month}/01/1920")
        lines.extend(f"{name}: 1ms" for name in f.clocks.SEQUENCE)
        lines.append("Total: 18ms")
    return lines+["[OnLeaveState]: World"]


def total(values):
    return sum(sum(c.values()) for c in values.values())


class FleetSpike(TestCase):
    def test_fixed_sequence(self):
        result = f.report()
        self.assertFalse(result["eligible_for_timing_comparison"] or result["eligible_for_economy_calibration"])
        self.assertIsNone(result["attempts_total"])
        self.assertIsNone(result["generator_time_ms"])
        self.assertIsNone(result["wall_time_ms"])
        self.assertEqual(result["setup_decode_errors"],dict(mission_store=1,campaign_store=1))
        self.assertEqual([r["total_ms"] for r in result["timers"]],[5975,2831,2889,41876])
        self.assertEqual([r["manage_ms"] for r in result["timers"]],[789,620,847,39414])
        self.assertEqual([r["refit_ms"] for r in result["timers"]],[174,166,166,165])
        for row in result["timers"]:
            self.assertEqual(sum(row["phase_ms"]),row["total_ms"])
        self.assertEqual(result["contrast"]["excess_over_earlier_manage_median_ms"],38625)
        self.assertEqual([r["active"] for r in result["boundaries"]],[876,876,887,897,900])
        self.assertEqual([r["full_crew_non_temporary"] for r in result["boundaries"]],[876,876,878,888,891])
        self.assertEqual([r["orders"] for r in result["intervals"]],[25,25,30,21])
        final = result["intervals"][-1]
        self.assertEqual(final["fresh_design_orders"],{"usa":{"BB":1}})
        self.assertEqual(final["for_sale_to_bulgaria"],{"usa":{"BC":1}})
        self.assertEqual(final["retained_links_to_newly_erased"],7)
        self.assertEqual(final["retained_other_differences"],dict(rows=3,slots=[23,24,26,27]))
        self.assertEqual([r["age_months"] for r in final["design_events"]],[0,48,50])
        self.assertEqual(final["reassigned_design_links"],0)
        self.assertEqual(final["removed_hulls"],0)

    def test_stock_balances(self):
        result = f.report()
        prior = result["boundaries"][0]
        for step,after in zip(result["intervals"],result["boundaries"][1:]):
            changes = {k:total(v) for k,v in step["transitions"].items()}
            released = sum(n for k,n in changes.items() if k.startswith("Commissioning_to_"))
            arrivals = sum(n for k,n in changes.items() if k in ("Added_to_Normal","Added_to_InSea"))
            self.assertEqual(after["active"],total(after["active_by_owner_type"]))
            self.assertEqual(after["active"]-prior["active"],released+arrivals)
            self.assertEqual(after["surface"]["Building"]-prior["surface"]["Building"],
                             total(step["new_orders"])-changes["Building_to_Commissioning"])
            self.assertEqual(after["indexed_surface_links"]-prior["indexed_surface_links"],step["orders"]+arrivals)
            prior = after

    def test_synthetic_linkage_and_logs(self):
        result = f.reduce([store(i) for i in range(5)],log())
        last = result["intervals"][-1]
        self.assertEqual(last["using_new_design"],1)
        self.assertEqual(last["retained_links_to_newly_erased"],1)
        self.assertTrue(last["design_events"][0]["slot69_zero"])
        self.assertEqual(last["design_events"][1]["if_selected_deletable_and_buildable"],"retain_on_age")
        self.assertEqual([m["event"] for m in result["timers"][-1]["pre_summary_messages"]],
                         ["delete","tonnage_clamp","weight_offset"])
        for name in ("Template","Replacement","demo","model",uid(1).decode()):
            self.assertNotIn(name,str(result))

    def test_empty_replaced_missing_and_different_fit_are_distinct(self):
        hull,other = sample(2,3,1),sample(2,3,3)
        erased = sample(1,7)
        self.assertEqual(f.link(hull,hull,{uid(1):erased}),("retained","erased",True))
        self.assertEqual(f.link(other,hull,{uid(1):erased}),("reassigned","erased",True))
        self.assertEqual(f.link(None,hull,{}),("new_hull","missing",None))
        erased[4][0][0] = 0
        self.assertEqual(f.link(hull,hull,{uid(1):erased}),("retained","erased",False))
        erased[2] = uid(1)
        with self.assertRaises(ValueError):
            f.link(hull,hull,{uid(1):erased})

    def test_refuse_bad_links_and_status_aliases(self):
        cases = ((0,2,b""),(0,66,True),(0,68,True),(0,69,99.),(0,87,True),
                 (1,1,uid(3)),(1,2,uid(7)),(1,10,b"second"),(1,62,b"italy"),
                 (2,4,[]),(2,44,True),(2,69,1.),(3,42,b"bulgaria"))
        for n,slot,value in cases:
            state = store(4)
            state[13][n][slot] = value
            with self.subTest(n=n,slot=slot),self.assertRaises(ValueError):
                f.fleet(state,4)

    def test_refuse_mixed_family_and_missing_hulls(self):
        for field,value in ((4,b"unrelated"),(5,[True]),(27,0),(34,2)):
            saves = [store(i) for i in range(5)]
            saves[1][field] = value
            with self.assertRaises(ValueError):
                f.reduce(saves,log())
        base = f.fleet(store(3),3)
        for change in (lambda rows:rows.pop(1),lambda rows:rows[3].__setitem__(68,True),
                       lambda rows:rows[3].__setitem__(67,2.),lambda rows:rows[2].__setitem__(64,[1]),
                       lambda rows:rows[0].__setitem__(20,42)):
            state = store(4)
            change(state[13])
            with self.assertRaises(ValueError):
                f._changes(base,f.fleet(state,4),4)

    def test_timer_and_signal_drift(self):
        fleet = [f.fleet(store(i),i) for i in range(5)]
        lines = log()
        for needle,replacement in (("04/01/1920","03/01/1920"),("1.7.0.0","1.7.0.1"),
                                   ("DeleteDesign Template","DeleteDesign Unknown"),
                                   ("'model'","'unrelated'"),("Replacement","Template"),("try 1","try 0"),
                                   ("Total: 18ms","Total: 19ms"),("ManageFleet: 1ms","ManageFleet: -1ms")):
            with self.subTest(needle=needle),self.assertRaises(ValueError):
                f.timings([s.replace(needle,replacement) for s in lines],fleet)
        for additional in ("[OnEnterState]: World","--- game start, version:1.7.0.0",
                           "Exception","[Ship] DeleteDesign Template, usa","[NextTurn]: Date: 05/01/1920"):
            with self.assertRaises(ValueError):
                f.timings(lines[:3]+[additional]+lines[3:],fleet)

    def test_reject_public_tampering_and_hide_private_errors(self):
        changed = deepcopy(f.report())
        changed["intervals"][-1]["orders"] += 1
        with patch.object(f,"read",return_value=changed),self.assertRaises(ValueError):
            f.report()
        with patch("sys.argv",["fleet_spike","--archive","unpublished/location"]), \
             redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err,self.assertRaises(SystemExit):
            f.main()
        self.assertNotIn("unpublished",err.getvalue())
        self.assertEqual(out.getvalue(),"")


if __name__=="__main__":
    main()
