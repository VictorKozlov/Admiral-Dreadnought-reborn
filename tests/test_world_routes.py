"""Synthetic boundary, ownership, transfer and settlement checks for WORLD-02."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from campaign import config, engine, lifecycle, world_routes as routes
from economy.model import DEFAULTS, Inputs


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "world-routes.json"


def fixture():
    return config.read(EXAMPLE)


def resolve(raw):
    base = config.resolve({k:v for k,v in raw.items() if k != "routes"},DEFAULTS)
    spec = routes.resolve(raw["routes"],base["nations"],base["months"],base["events"])
    return base,spec


def settle(base, spec, state, world, active=None, events=None):
    """Execute exactly one set of regular country steps, in reverse order."""
    month = state["month"] + 1
    events = engine.schedule(base).get(month,{}) if events is None else events
    original = deepcopy((spec,state,world,events))
    new, adjusted, scheduled, audit = routes.prepare(spec,state,month,world,events,active)
    if original != (spec,state,world,events) or scheduled != events:
        raise AssertionError("Changed an input or duplicated regular events")
    later, records = dict(world), []
    for n in reversed(new["settled"]):
        unit = base["nations"][n]
        later[n],row = engine.step(n,adjusted[n],unit,month,scheduled.get(n,[]),DEFAULTS,
                                   Inputs(**unit["inputs"]),base["shipping"],1900,1900)
        records.append(row)
    return new,audit,later,records


def series(raw=None, end=8):
    base,spec = resolve(fixture() if raw is None else raw)
    state,world = routes.initial(spec),engine.opening(base)
    result = {}
    for t in range(1,end+1):
        state,audit,later,rows = settle(base,spec,state,world)
        original = deepcopy((state,audit,later,rows))
        world,closed = routes.finish(spec,state,audit,later,rows)
        if original != (state,audit,later,rows) or later != world:
            raise AssertionError("Changed an input or posted twice")
        result[t] = (state,world,{r["nation"]:r for r in closed},{r["nation"]:r for r in rows})
    return result


class Configuration(unittest.TestCase):
    def test_canonical_and_detached(self):
        raw = fixture()
        _,a = resolve(raw)
        for values in (raw["nations"],raw["events"],raw["routes"]["changes"],raw["routes"]["links"],
                       raw["routes"]["provinces"],raw["routes"]["provinces"][0]["ports"]):
            values.reverse()
        _,b = resolve(raw)
        self.assertEqual(json.dumps(a,allow_nan=False),json.dumps(b,allow_nan=False))
        self.assertEqual(a["origin"],"synthetic")
        self.assertTrue(a["unsupported"])
        raw["routes"]["transfers"].clear()
        raw["routes"]["changes"][-1]["month"] = 7
        self.assertEqual(a,b)
        self.assertEqual(series(),series(fixture()))

    def test_unique_geography_known_ids_exclusive_opening_shares(self):
        for key,index,field,value in [
                ("provinces",0,"annual",12_000_000_000), ("provinces",1,"annual",0),
                ("provinces",0,"ports",["haven"]), ("provinces",1,"ports",["haven","haven"]),
                ("provinces",0,"owner","unknown"), ("links",1,"from","harbor"),
                ("links",1,"to","harbor"), ("links",0,"to","missing"),
                ("links",2,"annual",.005), ("links",0,"id","assistance"),
                ("changes",1,"id","occupation"), ("changes",1,"province","none"),
                ("changes",2,"link","unknown"), ("changes",0,"nation","north"),
                ("changes",2,"month",True), ("changes",3,"month",9),
                ("changes",0,"month",3), ("changes",3,"month",3),
                ("changes",3,"kind","block"), ("changes",0,"kind","raid"),
                ("changes",1,"month",1), ("changes",3,"month",1)]:
            raw = fixture()
            raw["routes"][key][index][field] = value
            with self.subTest(key=key,index=index,field=field,value=value), self.assertRaises(ValueError):
                resolve(raw)

    def test_reject_unknown_schemas_labels_and_installed_basis(self):
        for patch in ({"version":True}, {"unused":0}, {"provinces":[]}, {"links":None},
                      {"transfers":{"embargo":"allied"}}, {"transfers":{"assistance":"loan"}}):
            raw = fixture()
            raw["routes"].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                resolve(raw)
        raw = fixture()
        base,_ = resolve(raw)
        base["nations"]["north"]["basis"] = {}
        with self.assertRaisesRegex(ValueError,"synthetic"):
            routes.resolve(raw["routes"],base["nations"],8,base["events"])
        raw["events"][1]["amount"] = 10.001
        with self.assertRaisesRegex(ValueError,"whole cents"):
            resolve(raw)

    def test_no_silent_negative_or_vanished_income(self):
        raw = fixture()
        raw["nations"][0]["inputs"]["annual"] = 1_560_000_000
        with self.assertRaisesRegex(ValueError,"remaining annual"):
            series(raw,2)


class RouteFinance(unittest.TestCase):
    def test_one_province_two_ports_three_links_one_production_claim(self):
        result = series()
        for month,(a,b) in enumerate([(12,12),(10.44,13.02),(11.64,11.82),(11.64,11.82)] + [(12,12)]*4,1):
            state,world,audit,rows = result[month]
            self.assertEqual(rows["north"]["annual"],round(a*1e9))
            self.assertEqual(rows["south"]["annual"],round(b*1e9))
            self.assertEqual(rows["neutral"]["annual"],12e9)
            self.assertEqual(sum(state["province_cents"].values()),220_000_000_000)
            for key in ("harbor","roads"):
                self.assertEqual(state["ports"][key],"south" if month==2 else "north")
            self.assertEqual(sum(r["province_delta"] for r in audit.values()),0)
            self.assertEqual(sum(state["trade_cents"].values()),0 if 2<=month<=4 else 54_000_000_000)
            self.assertEqual(sum(r["annual"] for r in rows.values()),35.46e9 if 2<=month<=4 else 36e9)
            self.assertEqual(world["north"]["inputs"]["cash"],audit["north"]["cash"])
        self.assertEqual(result[2][2]["north"]["province_delta"],-1.2e9)
        self.assertEqual(result[2][2]["south"]["trade_delta"],-180e6)
        self.assertEqual(result[3][2]["north"]["ownership"][0]["ports"],["harbor","roads"])

    def test_local_lift_does_not_override_a_national_blockade(self):
        result = series()
        self.assertEqual(result[2][0]["access"]["primary"],["source_occupied"])
        self.assertEqual(result[3][0]["access"]["primary"],["blocked","target_blockade"])
        self.assertEqual(result[4][0]["access"]["primary"],["target_blockade"])
        self.assertEqual(result[5][0]["access"]["primary"],[])
        primary = next(r for r in result[4][2]["north"]["routes"] if r["id"]=="primary")
        self.assertEqual(primary["directive"],dict(id="withdraw",kind="lift"))
        self.assertFalse(primary["open"])
        self.assertEqual(result[4][2]["south"]["blockade_ids"],["embargo"])
        self.assertTrue(result[4][3]["south"]["blockade"])
        self.assertFalse(result[5][3]["south"]["blockade"])
        self.assertEqual([result[t][2]["north"]["first_changed_term"] for t in result],
                         [None,"annual","annual",None,"annual","transfer",None,None])

    def test_local_and_national_interdictions_are_distinct(self):
        raw = fixture()
        raw["routes"]["changes"] = raw["routes"]["changes"][2:]
        raw["events"][0]["nation"] = "neutral"
        result = series(raw)
        self.assertEqual(result[3][2]["north"]["trade_delta"],-240e6)
        self.assertEqual(result[3][2]["south"]["trade_delta"],0)
        self.assertFalse(result[3][3]["north"]["blockade"])
        self.assertEqual(result[3][2]["neutral"]["first_changed_term"],"blockade")
        self.assertEqual(result[4][2]["north"]["trade_delta"],240e6)
        self.assertEqual(result[5][2]["neutral"]["first_changed_term"],"blockade")

    def test_overlap_and_same_boundary_expiry(self):
        raw = fixture()
        raw["events"].append(dict(id="second",kind="blockade",nation="south",month=4,duration=2))
        result = series(raw)
        self.assertEqual(result[4][2]["south"]["blockade_ids"],["embargo","second"])
        self.assertEqual(result[5][2]["south"]["blockade_ids"],["second"])
        self.assertEqual(result[5][2]["north"]["trade_delta"],0)
        self.assertEqual(result[6][2]["north"]["trade_delta"],360e6)
        self.assertEqual(result[6][2]["north"]["first_changed_term"],"annual")
        self.assertEqual(result[6][2]["north"]["transfer_cents"],-40_000_001)

    def test_simultaneous_equal_exchanges_do_not_invent_production(self):
        raw = fixture()
        raw["routes"]["links"] = []
        raw["routes"]["provinces"][1]["annual"] = 1_200_000_000
        raw["routes"]["changes"] = raw["routes"]["changes"][:2] + [
            dict(id="other_take",month=2,kind="capture",province="strait",nation="north"),
            dict(id="other_return",month=3,kind="restore",province="strait")]
        result = series(raw)
        self.assertEqual(result[2][0]["owners"],dict(strait="north",headland="south"))
        self.assertEqual(result[3][0]["owners"],result[1][0]["owners"])
        for t in (2,3):
            for n in ("north","south"):
                self.assertEqual(len(result[t][2][n]["ownership"]),2)
                self.assertEqual(result[t][2][n]["annual_delta_cents"],0)
                self.assertEqual(result[t][3][n]["annual"],12e9)

    def test_bystander_and_no_interventions_match_engine(self):
        raw = fixture()
        base,_ = resolve(raw)
        baseline = engine.run(base)["rows"]
        result = series()
        for row in baseline:
            if row["nation"]=="neutral":
                self.assertEqual(result[row["month"]][3]["neutral"],{k:v for k,v in row.items() if k!="date"})
        raw["routes"]["changes"] = []
        raw["events"] = raw["events"][1:]
        del raw["routes"]["transfers"]
        base,_ = resolve(raw)
        result = series(raw)
        for row in engine.run(base)["rows"]:
            self.assertEqual(result[row["month"]][3][row["nation"]],{k:v for k,v in row.items() if k!="date"})

    def test_organic_growth_and_regular_war_survive_once(self):
        raw = fixture()
        raw["nations"][0]["inputs"]["raw_growth"] = .005
        raw["events"].append(dict(id="conflict",kind="war",nation="north",month=2,duration=3))
        result = series(raw)
        for t in range(2,9):
            prior = result[t-1][3]["north"]["next_annual"]
            plan = result[t][2]["north"]
            self.assertEqual(plan["annual_before"],prior)
            self.assertEqual(plan["annual"],prior+plan["annual_delta_cents"]/100)
            self.assertEqual(result[t][3]["north"]["war"],2<=t<=4)
        self.assertGreater(result[5][3]["north"]["annual"],12e9)

    def test_two_directions_and_zero_net_still_require_both_postings(self):
        raw = fixture()
        control = fixture()
        control["events"] = control["events"][:1]
        del control["routes"]["transfers"]
        a,b = series(raw),series(control)
        self.assertEqual(a[6][0]["posted"],["assistance","indemnity"])
        self.assertEqual(len(a[7][0]["posted"]),4)
        for n,sign in (("north",-1),("south",1)):
            self.assertEqual(a[6][2][n]["transfer_cents"],sign*40_000_001)
            for t in (6,7,8):
                self.assertAlmostEqual(a[t][3][n]["cash"]-b[t][3][n]["cash"],sign*400_000.01,places=5)
                self.assertEqual(a[t][3][n]["budget"],b[t][3][n]["budget"])
                self.assertEqual(a[t][3][n]["expenses"],b[t][3][n]["expenses"])
            self.assertEqual(a[7][2][n]["transfer_cents"],0)
            self.assertEqual([r["kind"] for r in a[7][2][n]["transfers"]],["reparations","allied"])
            self.assertEqual(a[8][2][n]["transfers"],[])


class Integrity(unittest.TestCase):
    def test_bad_schedules_fail_before_settlement(self):
        base,spec = resolve(fixture())
        for t in (3,6):
            state,world,_,_ = series(end=t-1)[t-1]
            for fault in ("missing","repeated","wrong_month","wrong_owner","extra","swapped"):
                events = engine.schedule(base)[t]
                e = events["south"][0]
                if fault=="missing":
                    events["south"].pop(0)
                if fault=="repeated":
                    events["south"].append(e)
                if fault=="wrong_month":
                    events["south"][0] = dict(e,month=t-1)
                if fault=="wrong_owner":
                    events["neutral"] = [e]
                if fault=="extra":
                    events["south"].append(dict(e,id="fake"))
                if fault=="swapped":
                    events["south"][0] = dict(e,kind="war")
                with self.subTest(t=t,fault=fault), self.assertRaises(ValueError):
                    routes.prepare(spec,state,t,world,events)

    def test_corrupt_receipts_never_certify(self):
        base,spec = resolve(fixture())
        state,world,_,_ = series(end=6)[6]
        batch = settle(base,spec,state,world)
        for fault in ("no_id","repeat_id","wrong_id","extra_id","wrong_net","wrong_cash","extra_cent",
                      "cash_carry","income_carry","wrong_month","wrong_leg","missing","wrong_opening"):
            new,audit,later,records = deepcopy(batch)
            row = next(r for r in records if r["nation"]=="north")
            if fault=="no_id":
                row["events"] = ""
            if fault=="repeat_id":
                row["events"] += "|support"
            if fault=="wrong_id":
                row["events"] = "assistance|indemnity"
            if fault=="extra_id":
                row["events"] += "|unplanned"
            if fault=="wrong_net":
                row["net"] += 1
            if fault=="wrong_cash":
                row["cash"] += .01
            if fault=="extra_cent":
                row["transfer"] += .01
            if fault=="cash_carry":
                later["north"]["inputs"]["cash"] += .01
            if fault=="income_carry":
                later["north"]["inputs"]["annual"] += 1
            if fault=="wrong_month":
                row["month"] = 6
            if fault=="wrong_leg":
                next(r for r in audit if r["nation"]=="north")["transfers"][0]["signed_cents"] += 1
            if fault=="missing":
                records.pop()
            if fault=="wrong_opening":
                row["opening"] += 1
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                routes.finish(spec,new,audit,later,records)

    def test_decline_a_payment_lost_at_float_precision(self):
        raw = fixture()
        raw["events"][1]["amount"] = 800_000.01
        base,spec = resolve(raw)
        state,world,_,_ = series(raw,5)[5]
        # Deliberately invalid extreme continuation. At this magnitude adding
        # the one-cent difference leaves a binary64 balance unchanged.
        world["north"]["inputs"]["cash"] = 1e20
        batch = settle(base,spec,state,world)
        with self.assertRaisesRegex(ValueError,"cent ledger"):
            routes.finish(spec,*batch)

    def test_serialized_checkpoint_is_replayed_and_bound_to_month(self):
        base,spec = resolve(fixture())
        result = series()
        state,world,_,_ = result[3]
        checkpoint = json.loads(json.dumps([state,world],allow_nan=False))
        routes.validate_state(spec,checkpoint[0],3,sorted(base["nations"]))
        self.assertEqual(settle(base,spec,*checkpoint)[0],result[4][0])
        for field,wrong in (("version",True),("month",3.0),("ports",{}),("owners",{}),
                            ("access",{}),("absent_since",{"north":4}),("posted",["support"]),
                            ("trade_cents",{}),("national",{}),("blocked",[]),("extra",None)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                routes.validate_state(spec,dict(state,**{field:wrong}),3)
        for month,roster in ((4,sorted(base["nations"])),(3,["north"])):
            with self.assertRaises(ValueError):
                routes.validate_state(spec,state,month,roster)

    def test_inactive_trade_and_both_transfer_legs_suppressed(self):
        raw = fixture()
        raw["routes"]["changes"] = []
        base,spec = resolve(raw)
        life = lifecycle.resolve({"inactive":["south"]},spec["nations"],8)
        members = lifecycle.opening(life)
        world,state = engine.opening(base),routes.initial(spec)
        frozen = deepcopy(world["south"])
        for month in range(1,9):
            events,skipped = lifecycle.before_month(life,members,month,engine.schedule(base).get(month,{}))
            state,audit,later,records = settle(base,spec,state,world,members["active"],events)
            world,closed = routes.finish(spec,state,audit,later,records)
            members,_ = lifecycle.after_month(life,members,month,f"1900-{month:02}",records,skipped)
            routes.validate_state(spec,state,month,members["settled"])
            self.assertEqual(world["south"],frozen)
            self.assertEqual(state["access"]["primary"],["target_inactive"])
            self.assertEqual(state["posted"],[])
            self.assertTrue(all(r["transfer_cents"]==0 for r in closed))
            self.assertEqual(world["north"]["inputs"]["annual"],11.64e9)
        self.assertEqual(len(state["skipped"]),4)

    def test_absence_never_erases_prior_payment_or_allows_reentry(self):
        base,spec = resolve(fixture())
        state,world,_,_ = series(end=6)[6]
        new,audit,later,records = settle(base,spec,state,world,["north","neutral"],{})
        routes.finish(spec,new,audit,later,records)
        self.assertEqual(new["posted"],["assistance","indemnity"])
        self.assertEqual(new["skipped"],["compensate","support"])
        self.assertEqual(new["absent_since"],{"south":7})
        with self.assertRaises(ValueError):
            routes.prepare(spec,new,8,later,{})
        with self.assertRaises(ValueError):
            routes.prepare(spec,state,7,world,engine.schedule(base)[7],["north","neutral"])

    def test_reject_future_territorial_change_involving_an_inactive_power(self):
        base,spec = resolve(fixture())
        for t in (2,3):
            state,world,_,_ = series(end=t-1)[t-1]
            with self.subTest(month=t), self.assertRaisesRegex(ValueError,"territory"):
                routes.prepare(spec,state,t,world,{},["neutral","north"])


if __name__ == "__main__":
    unittest.main()
