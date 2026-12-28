"""DES-10. Numeric round trips and authoritative shipping comparisons.

Set ADMIRAL_MENU_FULL=1 to rebuild and verify all 11,256 four-month paths.
"""
import json
from math import fsum
import os
from unittest import TestCase, skipUnless

from campaign import service_advice as advisor, service_menu as menu


def value(columns,fields,key,setting):
    series = columns[fields[key]]
    return series[0 if len(series)==1 else setting+100]


def restored(columns,scenario,path,setting,reserve):
    """Use the same lookups and comparisons as an offline consumer."""
    record = {k:value(columns,path["values"],k,setting) for k in path["values"]}
    closes = [value(columns,m,"cash",setting) for m in path["months"]]
    i = next((i for i,cash in enumerate(closes) if cash<reserve),None)
    dates = scenario["dates"]+[scenario["closing_date"]]
    record.update(funded_now=closes[0]>=reserve,funded=min(closes)>=reserve,
                  first_short=None if i is None else dates[i],first_short_close=None if i is None else dates[i+1])
    return record


class ServiceMenu(TestCase):
    def test_pool_shares_constants_without_coercing_booleans(self):
        pool = menu._Columns()
        self.assertEqual(pool.put([0]*201),pool.put([0]*201))
        self.assertNotEqual(pool.put([0]*201),pool.put([False]*201))
        self.assertEqual(pool.values,[[0],[False]])
        with self.assertRaisesRegex(ValueError,"Incomplete"):
            pool.put(range(200))
        with self.assertRaisesRegex(ValueError,"Incomplete"):
            pool.put(range(202))

    def test_binary64_browser_boundary_is_lossless(self):
        for x in (0.,.5,1-2**-24,1.,1+2**-23,7457579008.,7457579009.,-123.25,2**53-1):
            self.assertEqual(x,json.loads(json.dumps(menu._number(x)),parse_int=float))
        for x in (True,None,"0",float("nan"),float("inf"),2**53,-2**53):
            with self.assertRaisesRegex(ValueError,"Unsafe"):
                menu._number(x)

    def test_full_current_column_matches_direct_complete_grid(self):
        packet = advisor.example(stress="none")
        ctx = advisor._prepare(packet)
        pool = menu._Columns()
        path = menu._path(pool,ctx,"current")
        columns = json.loads(json.dumps(pool.values,allow_nan=False),parse_int=float)
        expected = advisor.preview(packet)
        for action in expected["actions"]:
            result = restored(columns,expected,path,action["setting"],0)
            self.assertEqual(result,action["results"]["current"])
        self.assertEqual(value(columns,path["values"],"capacity",25),.9999799132347107)
        self.assertIs(value(columns,path["values"],"full",25),False)
        self.assertIs(value(columns,path["values"],"full",26),True)
        self.assertEqual(value(columns,path["values"],"first_bill",25),"1920-04")
        self.assertIsNone(value(columns,path["values"],"first_bill",26))
        self.assertEqual(value(columns,path["months"][1],"bill",25),169338688)

    def test_missing_or_misdated_effect_rejected(self):
        packet = advisor.example()
        sample = advisor.detail(packet,25)
        result = sample["result"]
        dates = [r["opening"]["date"] for r in sample["rows"]]
        months = [menu._monthly(r) for r in sample["rows"]]
        for mutation in (dict(first_bill=dates[0]),dict(full=True),dict(min_cash=0),
                         dict(bills=result["bills"]+1),dict(total_fee=0)):
            with self.assertRaises(ValueError):
                menu._metric_row(dict(result,**mutation),months,dates)
        with self.assertRaises(ValueError):
            menu._metric_row(result,months[:-1],dates)


@skipUnless(os.environ.get("ADMIRAL_MENU_FULL")=="1","Full offline advisor export")
class FullMenu(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = menu.data()
        # Simulate a JSON consumer that uses a binary64 number for every
        # integer dollar token, preserving booleans and dates separately.
        cls.columns = json.loads(json.dumps(cls.data["columns"],allow_nan=False),parse_int=float)

    def test_complete_and_deterministic(self):
        self.assertEqual(self.data["settings"],list(range(-100,101)))
        self.assertEqual(tuple(self.data["scenarios"]),menu.CONTEXTS)
        self.assertEqual(len(self.data["scenarios"]),8)
        self.assertFalse(self.data["holdout_eligible"] or self.data["verified_game_replay"])
        self.assertEqual(self.columns,self.data["columns"])
        self.assertTrue(all(len(c) in (1,201) for c in self.columns))
        self.assertEqual(len(self.columns),len({menu._json(c) for c in self.columns}))
        other = menu.data()
        self.assertEqual(self.data,other)
        other["columns"][0].clear()
        self.assertTrue(self.data["columns"][0])
        paths = {k for names in self.data["stresses"].values() for k in names}
        self.assertEqual(len(paths),7)
        count = 0
        for s in self.data["scenarios"].values():
            self.assertEqual(s["paths"].keys(),paths)
            for p in s["paths"].values():
                self.assertEqual(set(p["values"]),set(menu.METRICS))
                self.assertEqual(len(p["months"]),4)
                self.assertTrue(all(set(m)==set(menu.MONTHLY) for m in p["months"]))
                for setting in self.data["settings"]:
                    cells = [{k:value(self.columns,m,k,setting) for k in m} for m in p["months"]]
                    r = restored(self.columns,s,p,setting,0)
                    self.assertIs(r["full"],cells[0]["capacity"]>=1)
                    self.assertEqual(r["last_cash"],cells[-1]["cash"])
                    self.assertEqual(r["min_cash"],min(m["cash"] for m in cells))
                    self.assertEqual(r["bills"],fsum(m["bill"] for m in cells[1:]))
                    self.assertEqual(r["cash_change"],r["last_cash"]-s["opening"]["cash"])
                    count += 1
        self.assertEqual(count,11256)

    def test_every_scenario_and_stress_against_advisor(self):
        # Current is stored just once even though it appears under all four sets.
        for name,s in self.data["scenarios"].items():
            for stress,paths in self.data["stresses"].items():
                selection = {-100,100,0,s["opening"]["requested"]}
                for path in paths:
                    p = s["paths"][path]
                    first = next((k for k in self.data["settings"] if value(self.columns,p["values"],"full",k)),None)
                    if first is not None:
                        selection.update((first,max(-100,first-1)))
                reserve = 7457579009 if name=="1920-normal" else 0
                packet = dict(menu._packet(name,stress),settings=sorted(selection),reserve=reserve)
                reference = advisor.preview(packet)
                self.assertEqual(s["dates"],reference["dates"])
                self.assertEqual(s["closing_date"],reference["closing_date"])
                self.assertEqual(s["opening"]["commitments"],reference["opening"]["commitments"])
                for path,source in zip(paths,reference["cases"],strict=True):
                    p = s["paths"][path]
                    self.assertEqual((p["label"],p["factor"]),(source["label"],source["factor"]))
                    for action in reference["actions"]:
                        actual = restored(self.columns,s,p,action["setting"],reserve)
                        self.assertEqual(actual,action["results"][source["id"]])
                    point = s["opening"]["requested"]
                    rows = advisor.detail(packet,point,source["id"])["rows"]
                    self.assertEqual(p["opening_annual"],rows[0]["opening"]["annual"])
                    for m,row in zip(p["months"],rows,strict=True):
                        prices,after = row["posting"],row["closing"]
                        expected = dict(annual=prices["annual"],cash=after["cash"],capacity=after["capacity"],
                                        budget=prices["budget"],fee=prices["shipping"],bill=prices["loss_bill"],
                                        training=prices["training"],research=prices["research"],
                                        expenses=prices["expenses"],net=prices["net"])
                        self.assertEqual({k:value(self.columns,m,k,point) for k in m},expected)

    def test_exact_threshold_and_reserve_change_at_one_dollar(self):
        scenarios = self.data["scenarios"]
        for name,capacity,full in (("full",1.,True),("one_below",1-2**-24,False)):
            v = scenarios[name]["paths"]["current"]["values"]
            self.assertEqual(value(self.columns,v,"capacity",0),capacity)
            self.assertIs(value(self.columns,v,"full",0),full)
        s = scenarios["1920-normal"]
        paths = [s["paths"][name] for name in self.data["stresses"]["wide"]]
        for reserve,expected in ((7457579008,28),(7457579009,None)):
            first = next((k for k in self.data["settings"] if all(
                value(self.columns,p["values"],"full",k) and
                value(self.columns,p["values"],"min_cash",k)>=reserve for p in paths)),None)
            self.assertEqual(first,expected)
