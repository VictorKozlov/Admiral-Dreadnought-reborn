"""NAVY-03. Synthetic routes and ordinary per-vessel billing, no installed data."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from campaign import config, engine, movement, world_routes
from economy.model import DEFAULTS, Inputs


EXAMPLE = Path(__file__).resolve().parents[1]/"examples"/"movement.json"


def example():
    return config.read(EXAMPLE)


def setup(raw):
    base = config.resolve({k:v for k,v in raw.items() if k!="movement"},DEFAULTS)
    spec = movement.resolve(raw["movement"],base["nations"],base["routes"],base["months"])
    return base,spec


def simulate(raw, *, until=15, resume=None, inactive_from=16, corrupt=None):
    """Use real country settlements in reverse order. Keep closing inputs immutable."""
    base,spec = setup(raw)
    if resume is None:
        state = movement.initial(spec)
        routes = world_routes.initial(base["routes"])
        world = engine.opening(base)
    else:
        state,routes,world = resume
    history = {}
    schedule = engine.schedule(base)
    for turn in range(state["month"]+1,until+1):
        date = engine.calendar(base["start"],turn)
        year = int(date[:4])
        active = sorted(world) if turn<inactive_from else ["south"]
        routes,adjusted,events,route_audit = world_routes.prepare(
            base["routes"],routes,turn,world,schedule.get(turn,{}),active)
        source = (spec,state,routes,adjusted,base["nations"])
        copy = deepcopy(source)
        units,receipt = movement.prepare(spec,state,turn,routes,adjusted,base["nations"])
        later,records,vessels = dict(world),[],[]
        for nation in reversed(active):
            unit = units[nation]
            later[nation],row = engine.step(nation,adjusted[nation],unit,turn,events.get(nation,[]),
                                           DEFAULTS,Inputs(**unit["inputs"]),base["shipping"],
                                           year,year+int(date.endswith("-12")),vessels)
            row["date"] = date
            records.append(row)
        world,_ = world_routes.finish(base["routes"],routes,route_audit,later,records)
        if corrupt and turn==until:
            corrupt(receipt,records,vessels)
        before = deepcopy((later,records,vessels))
        state,audit = movement.finish(spec,state,turn,date,routes,receipt,later,records,vessels)
        stripped = [{k:v for k,v in r.items() if k!="convoy_sailed_nm"} for r in records]
        if source!=copy or before!=(later,stripped,vessels):
            raise AssertionError("Standing orders, world, money or vessel bills changed")
        history[turn] = ({r["force"]:r for r in audit},{r["nation"]:r for r in records},state)
    return history,[state,routes,world]


class TaskForces(unittest.TestCase):
    def test_port_readiness_shortest_hull_and_supply(self):
        log,_ = simulate(example(),until=5)
        a = {m:v[0]["screen"] for m,v in log.items()}
        self.assertEqual(a[1]["issued"]["reasons"],["unready:gull","range:kite"])
        self.assertEqual(a[2]["issued"]["reasons"],["fuel:kite"])
        self.assertFalse(a[2]["issued"]["accepted"])
        self.assertTrue(a[3]["issued"]["accepted"])
        self.assertEqual([log[m][1]["north"]["unit_fuel"] for m in log],[0,0,0,48000,0])
        self.assertEqual(a[4]["scheduled"]["id"],"bunker")
        self.assertEqual(a[4]["vessels"][1]["fraction"],.5)
        self.assertEqual(a[4]["next_exposure_nm"],400)
        self.assertEqual(log[4][1]["north"]["convoy_exposure_nm"],0)
        self.assertEqual(log[5][1]["north"]["convoy_exposure_nm"],400)
        self.assertEqual(log[5][1]["south"]["convoy_exposure_nm"],0)
        self.assertEqual(log[4][1]["north"]["unit_movement"],0)
        self.assertEqual(log[5][1]["north"]["unit_movement"],50000)
        self.assertEqual(a[5]["action"],"sail")

    def test_closed_destination_then_cancelled_departure_and_return(self):
        log,_ = simulate(example())
        a = {m:v[0]["screen"] for m,v in log.items()}
        self.assertEqual([a[m]["remaining_nm"] for m in (5,6,7,8)],[500,500,100,0])
        self.assertEqual([a[m]["convoy_sailed_nm"] for m in (5,6,7,8)],[400,0,400,100])
        self.assertEqual(a[6]["access_reasons"],["target_occupied"])
        self.assertEqual(a[6]["phase"],"held")
        self.assertIsNone(a[6]["port"])
        self.assertEqual(log[6][1]["north"]["unit_movement"],50000)
        self.assertEqual([v["fuel_after_nm"] for v in a[8]["vessels"]],[500,100])
        self.assertEqual((a[8]["port"],a[8]["arrival_date"]),("bay","1910-08"))
        self.assertEqual(a[9]["action"],"return")
        self.assertAlmostEqual(log[9][1]["north"]["unit_fuel"],86400+48000*900/1400)
        self.assertEqual(a[10]["access_reasons"],["blocked"])
        self.assertEqual(a[10]["phase"],"cancelled")
        self.assertEqual(a[10]["port"],"bay")
        self.assertEqual(log[10][1]["north"]["unit_movement"],0)
        self.assertEqual((a[12]["source"],a[12]["target"]),("bay","haven"))
        self.assertEqual((a[14]["port"],a[14]["arrival_date"]),("haven","1911-02"))
        self.assertEqual(a[15]["action"],"return")
        self.assertEqual(sum(r["convoy_exposure_nm"] for r in a.values()),2600)
        self.assertEqual(sum(r["convoy_sailed_nm"] for r in a.values()),1800)

    def test_no_second_charge_or_implicit_loss_against_idle_control(self):
        raw = example()
        base,_ = setup(raw)
        log,_ = simulate(raw)
        control = engine.run(base)
        rows = [v[1]["north"] for v in log.values()]
        idle = [r for r in control["rows"] if r["nation"]=="north"]
        self.assertEqual(sum(r["unit_movement"] for r in rows),7*50000)
        self.assertEqual(sum(r["unit_maintenance"] for r in rows),15*60000)
        self.assertAlmostEqual(idle[-1]["cash"]-rows[-1]["cash"],350000+48000+86400+48000*900/1400,places=5)
        for a,b in zip(rows,idle):
            for k in ("annual","budget","capacity","loss_income","shipping","loss_bill"):
                self.assertEqual(a[k],b[k])
            self.assertAlmostEqual(a["fleet"]-b["fleet"],a["unit_fuel"]+a["unit_movement"])

    def test_json_resume_at_pending_supply_and_halfway(self):
        raw = example()
        log,final = simulate(raw)
        for pause in (3,4,6,8,9,14):
            _,saved = simulate(raw,until=pause)
            continued,end = simulate(raw,resume=json.loads(json.dumps(saved,allow_nan=False)))
            self.assertEqual(continued,{m:v for m,v in log.items() if m>pause})
            self.assertEqual(final,end)

    def test_access_is_checked_again_before_bunkering(self):
        raw = example()
        raw["events"]=[dict(id="embargo",kind="blockade",month=4,duration=1,nation="north")]
        log,_ = simulate(raw,until=4)
        audit = log[4][0]["screen"]
        self.assertEqual(audit["phase"],"cancelled")
        self.assertEqual(audit["access_reasons"],["blockade"])
        self.assertEqual(log[4][1]["north"]["unit_fuel"],0)
        self.assertEqual(audit["issued"]["reasons"],["source_blockade","fuel:kite"])

    def test_bounded_departure_exact_fuel_ongoing_order_and_horizon(self):
        raw = example()
        raw["movement"]["forces"][0]["hulls"]["kite"].update(range_nm=900,fuel_nm=900)
        raw["movement"]["orders"].append(dict(id="too_late",month=15,force="screen",kind="refuel"))
        log,_ = simulate(raw)
        self.assertTrue(log[2][0]["screen"]["issued"]["accepted"])
        self.assertEqual(log[3][0]["screen"]["issued"]["reasons"],["underway"])
        self.assertEqual(log[5][0]["screen"]["vessels"][1]["fuel_after_nm"],0)
        self.assertEqual(log[15][0]["screen"]["issued"]["reasons"],["horizon"])

    def test_inactive_task_force_freezes_mid_passage(self):
        raw = example()
        raw["routes"]["changes"]=[]
        log,_ = simulate(raw,inactive_from=6)
        for turn in range(6,16):
            self.assertEqual(log[turn][2]["forces"],log[5][2]["forces"])
            self.assertEqual(log[turn][0]["screen"]["phase"],"frozen")
            self.assertNotIn("north",log[turn][1])
            self.assertEqual(log[turn][0]["screen"]["vessels"][0]["costs"],{})
        self.assertEqual(log[8][0]["screen"]["issued"]["reasons"],["inactive"])

    def test_inactive_owner_cannot_execute_a_pending_purchase(self):
        raw = example()
        raw["routes"]["changes"]=[]
        log,_ = simulate(raw,until=5,inactive_from=4)
        self.assertEqual(log[4][0]["screen"]["scheduled"]["id"],"bunker")
        self.assertIsNone(log[5][0]["screen"]["scheduled"])
        self.assertEqual(log[3][2]["forces"],log[5][2]["forces"])
        self.assertEqual(log[5][0]["screen"]["vessels"][1]["fuel_after_nm"],500)

    def test_only_synthetic_route_openings_and_consistent_positions(self):
        raw = example()
        base,spec = setup(raw)
        with self.assertRaises(ValueError):
            movement.resolve(raw["movement"],base["nations"],None,15)
        historical = deepcopy(base["nations"])
        historical["north"]["basis"] = {}
        with self.assertRaises(ValueError):
            movement.resolve(raw["movement"],historical,base["routes"],15)
        _,(state,routes,world) = simulate(raw,until=5)
        routes,world,_,_ = world_routes.prepare(base["routes"],routes,6,world,{})
        for patch in (dict(port="haven"),dict(leg=None),dict(leg={}),dict(exposure_nm=100),
                      dict(fuel_nm={"kite":0,"gull":1000})):
            changed = deepcopy(state)
            changed["forces"]["screen"].update(patch)
            with self.assertRaises(ValueError):
                movement.prepare(spec,changed,6,routes,world,base["nations"])

    def test_multiple_forces_preserve_unrelated_hull_commands(self):
        raw = example()
        m = raw["movement"]
        m["forces"].append(dict(id="reserve",nation="north",port="haven",nm_per_month=900,
                                hulls={"gull":m["forces"][0]["hulls"].pop("gull")}))
        m["orders"].append(dict(id="scout",month=4,force="reserve",kind="sail",link="sound"))
        fleet = raw["fleets"]["north"]
        fleet["units"]["free"] = dict(fleet["units"]["kite"])
        fleet["actions"] = [dict(month=5,vessel="free",kind="sail")]
        log,_ = simulate(raw,until=5)
        self.assertEqual(log[5][0]["reserve"]["arrival_date"],"1910-05")
        self.assertEqual(log[5][1]["north"]["convoy_sailed_nm"],1300)
        self.assertEqual(log[5][1]["north"]["unit_movement"],90000)

    def test_identity_order_and_input_validation(self):
        for error in ("bad_version","foreign_port","unknown_hull","too_much","zero","double_group",
                      "command","supply","duplicate_order","duplicate_month","unknown_link","unknown_field",
                      "missing_fleet","bad_flag","unavailable","cross_owner","bad_speed","wrong_kind"):
            raw = example()
            m,n = raw["movement"],raw["fleets"]["north"]
            f = m["forces"][0]
            if error=="bad_version": m["version"]=True
            if error=="foreign_port": f["port"]="bay"
            if error=="unknown_hull": f["hulls"]["bad"]=f["hulls"].pop("kite")
            if error=="too_much": f["hulls"]["kite"]["fuel_nm"]=1001
            if error=="zero": m["distances_nm"]["sound"]=0
            if error=="double_group": m["forces"].append(dict(f,id="reserve"))
            if error=="command": n["actions"]=[dict(month=12,vessel="kite",kind="sail")]
            if error=="supply": n["supplies"]=[dict(month=5,vessel="kite",fuel=.2)]
            if error=="duplicate_order": m["orders"][1]["id"]="far_run"
            if error=="duplicate_month": m["orders"][1]["month"]=1
            if error=="unknown_link": m["orders"][1]["link"]="invalid"
            if error=="unknown_field": m["probability"]=.2
            if error=="missing_fleet": del raw["fleets"]
            if error=="bad_flag": n["units"]["kite"]["low_fuel"]=True
            if error=="unavailable": n["units"]["kite"]["status"]="Mothballed"
            if error=="cross_owner": raw["fleets"]["south"]=deepcopy(n)
            if error=="bad_speed": f["nm_per_month"]=True
            if error=="wrong_kind": m["orders"][2]["kind"]="attack"
            with self.subTest(error=error), self.assertRaises(ValueError):
                setup(raw)

    def test_cannot_alter_status_cost_or_exposure(self):
        for corrupt in (lambda p,r,v:p["screen"].update(sailed_nm=399),
                        lambda p,r,v:r[1].update(convoy_exposure_nm=0),
                        lambda p,r,v:v[0].update(status="Normal"),
                        lambda p,r,v:v[0].update(movement=0),
                        lambda p,r,v:v[0].update(fuel=1),
                        lambda p,r,v:v.append(dict(v[0])),
                        lambda p,r,v:v.pop()):
            with self.assertRaises(ValueError):
                simulate(example(),until=5,corrupt=corrupt)


if __name__=="__main__":
    unittest.main()
