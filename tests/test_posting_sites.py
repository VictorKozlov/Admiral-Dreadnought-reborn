"""ECO-03. Public-boundary and generated controls. No game files required."""
from pathlib import Path
import json
import struct
from unittest import TestCase, main
from unittest.mock import patch

from campaign import posting_trace, relief
from campaign.config import read
from campaign.fleet import single
from tools import posting_sites as sites


def rank(x):
    return struct.unpack(">I",struct.pack(">f",x))[0]


def at(k):
    return struct.unpack(">f",struct.pack(">I",k))[0]


def contains(ranges,x):
    return any(a<=x<=b for a,b in ranges)


class Sites(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = sites.report()
        cls.jan = cls.result["january_conditional"]
        cls.bands = cls.jan["required_extra_credit"]

    def test_partial_evidence_stays_partial(self):
        r = self.result
        self.assertIsNone(r["verification"])
        self.assertFalse(any(r[k] for k in posting_trace.GUARDS))
        self.assertEqual([m["change"] for m in r["months"]],[18314000,17652328,17423216,17687216,19542960])
        for row in r["months"]:
            self.assertEqual(row["status"],"incomplete")
            for k in ("operating","transfer","other"):
                self.assertIsNone(row[k])
        self.assertIsNone(self.jan["identified_cause"])
        self.assertIsNone(self.jan["observed_extra"])
        self.assertEqual(r["answer"]["observed_interval_change"],-21537168)
        self.assertIsNone(r["answer"]["observed_amount"])
        json.dumps(r,allow_nan=False)

    def test_changed_evidence_requires_review(self):
        public = posting_trace.public_gaps()
        public["months"][0]["observations"]["cash"]["transfer_change"] = 0
        with patch.object(posting_trace,"public_gaps",return_value=public), self.assertRaises(ValueError):
            sites.report()

    def test_distinct_phases_and_no_false_relation_write(self):
        self.assertEqual(sites.STORE[sites.TURN],(6516,6670))
        self.assertEqual(sites.STORE[sites.ANSWER],(663,758))
        self.assertEqual(len(sites.STORE[sites.PEACE]),3)
        self.assertEqual(sites.CALL[sites.TURN][28740],sites.ANSWER)
        self.assertEqual(sites.BRANCH[sites.TURN][27507],("jbe",28745))

    def test_locale_keys_are_joined_by_identity(self):
        text = "ignore;[ENEMY_MONEY]\nkey1;[FRIEND_MONEY]\nkey2;plain\n"
        self.assertEqual(sites._tags({"key1","key2"},text),{"key1":"friend"})
        for issue in ("key1;",text+"key1;again",text+"key2;again",
                      text.replace("plain","[ENEMY_MONEY] [FRIEND_MONEY]")):
            with self.assertRaises(ValueError):
                sites._tags({"key1","key2"},issue)
        codes = {c for g in sites.MARKERS.values() for pairs in g.values() for c in pairs}
        self.assertEqual(len(codes),18)
        self.assertTrue(codes.isdisjoint({"15_b","81_a","83_a"}))

    def test_optional_build_check_fail_closed(self):
        with patch.object(sites,"_index",side_effect=ValueError("Changed build")):
            # The public environment need not have the optional disassembler.
            with self.assertRaises((ImportError,ValueError)):
                sites.verify_game(Path("no-game-here"))

    def test_expiry_overlap_is_a_single_operating_value(self):
        possible = self.jan["single_addends"]
        self.assertEqual(possible,dict(low=18313998,high=18314002,count=3))
        for name,case in self.bands.items():
            self.assertEqual(contains(case["after"],0),name=="expiry")
        lo,hi = self.bands["expiry"]["operating"]
        self.assertEqual([v for v in (18313998,18314000,18314002) if lo<=v<=hi],[18314002])
        self.assertEqual(self.bands["expiry"]["after"],[[0,at(rank(4)-1)]])
        self.assertEqual(self.bands["expiry"]["before"],[[0,2]])
        self.assertEqual(sites.compatible(56529352,74843352,[18314004]*2,"after"),[])

    def test_complete_local_enumeration_including_missing_ties(self):
        # Independent forward enumeration of every possible credit and every
        # binary32 amount in a window extending past both reported edges.
        case = self.bands["regional_first"]
        self.assertEqual(len(case["after"]),10)
        self.assertFalse(contains(case["after"],169436))
        self.assertTrue(contains(case["before"],169436))
        for when in ("before","after"):
            def pays(net,gift):
                x,y = (net,gift) if when=="after" else (gift,net)
                return single(single(56529352+x)+y)==74843352
            possible = {gift for gift in map(at,range(rank(169420),rank(169520)))
                        if any(pays(net,gift) for net in range(18144494,18144565,2))}
            reported = {at(i) for a,b in case[when] for i in range(rank(a),rank(b)+1)}
            self.assertEqual(possible,reported)

    def test_budget_bounds_replay_actual_multiplication_and_rounding(self):
        checks = self.jan["regional_first_then_tagged_payer_budget"]
        self.assertEqual([r["percent"] for r in checks],[1,10,15,25,30,50,75,80,100])
        for row in checks:
            intervals = row["allocation"]
            for x,y in intervals:
                for v,expected in ((x,True),(y,True),(at(rank(x)-1),False),(at(rank(y)+1),False)):
                    debit = relief.pay(0,v,-row["percent"])
                    self.assertEqual(contains(self.bands["regional_first"]["after"],-debit),expected)
        self.assertEqual(checks[0]["allocation"][0][0],16942802)
        self.assertEqual(checks[0]["allocation"][-1][-1],16950798)

    def test_counterparty_floor_only_under_the_extra_assumptions(self):
        paired = self.jan["paired_check"]
        self.assertIsNone(paired["observed_payer"])
        self.assertEqual(paired["arithmetic_example_only"]["individual_pairs"],81)
        limits = {r["nation"]:r for r in paired["conditional_floors"]}
        self.assertEqual(len(limits),9)
        self.assertEqual({n for n,r in limits.items() if r["equal_allocation_not_excluded_percent"]==[1]},
                         {"austria","japan","spain","usa"})
        panel = read(sites.transport_timing.REFERENCE)
        for row in panel["records"]:
            if row["turn"]==1 and row["nation"]!="italy":
                floor = limits[row["nation"]]["required_net_at_least"]
                def close(x):
                    return single(single(row["opening"]["cash"]+x)-169428.015625)
                self.assertLess(close(at(rank(floor)-1)),row["closing"]["cash"])
                self.assertGreaterEqual(close(floor),row["closing"]["cash"])

    def test_cross_check_recorded_writes_and_rounding(self):
        doc = read(posting_trace.EXAMPLES/"posting-trace.json")
        rows = doc["timeline"]
        doc["timeline"] = rows = rows[:5]
        doc["capture"].update(decisions=0,register=doc["capture"]["register"][:1])
        rows[-1]["cash"] = 8800000
        rows.insert(4,dict(seq=5,turn=1,id=2,kind="transfer",before=8700000,after=8800000,amount=99999.5))
        rows[-1]["seq"] = 6
        doc["capture"]["register"].append(dict(id=2,kind="transfer",phase="operating"))
        r = posting_trace.audit(doc)
        self.assertEqual(r["status"],"consistent_as_supplied")
        self.assertEqual(r["cash"]["transfer_change"],100000)
        cash = r["cash"]
        compatible = sites.compatible(cash["opening"],cash["arrival"],[r["pricing"]["observed_operating"]]*2,"after")
        self.assertEqual(compatible,[[99999.5,100000.5]])
        rows[4]["amount"] = at(rank(99999.5)-1)
        self.assertFalse(contains(compatible,rows[4]["amount"]))
        self.assertEqual(posting_trace.audit(doc)["status"],"inconsistent")

    def test_invalid_inputs_and_empty_float_intersection(self):
        for bounds in ([],[55,54],[0,5],[1,1000],[5,True],[2,float("nan")],[18314003]*2):
            with self.assertRaises(ValueError):
                sites.compatible(10,15,bounds,"after")
        for bad in (0,1.5,True,101):
            with self.assertRaises(ValueError):
                sites.compatible(10,15,[4]*2,"before",bad)
        for opening,arrival,order in ((5,5,"before"),(8.1,11,"after"),(1,2,None)):
            with self.assertRaises(ValueError):
                sites.compatible(opening,arrival,[4]*2,order)


if __name__=="__main__":
    main()
