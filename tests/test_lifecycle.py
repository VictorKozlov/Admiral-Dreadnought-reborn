"""CORE-05. Pure boundary checks. All observations and decisions are generated."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from campaign import lifecycle as rules
from campaign.config import read
from campaign.engine import calendar, schedule


EXAMPLE = Path(__file__).resolve().parents[1]/"examples"/"lifecycle.json"
POWERS = ("north","south","west")


def example():
    return read(EXAMPLE)


def spec(**kwargs):
    return rules.resolve(kwargs, POWERS, 6)


def decision(name, month, default="loss", **kwargs):
    return dict(nation=name,id="decide_"+name,month=month,default=default,**kwargs)


def settle(plan, previous, cash=None, delivered=None, events=None):
    turn = previous["month"]+1
    rows = [dict(nation=n, month=turn, cash=(cash or {}).get(n,100), delivered=(delivered or {}).get(n,0))
            for n in reversed(previous["active"])]
    date = calendar("1910-11",turn)
    before = deepcopy((plan,previous,rows,events))
    _,skipped = rules.before_month(plan,previous,turn,events or {})
    state,audit = rules.after_month(plan,previous,turn,date,rows,skipped)
    rules.validate_state(plan,state,turn)
    if before != (plan,previous,rows,events):
        raise AssertionError("Boundary reduction mutated an input")
    return state,audit


class Lifecycle(unittest.TestCase):
    def test_canonical_inputs_raw_independence_and_origin(self):
        raw = example()["lifecycle"]
        first = rules.resolve(raw, reversed(POWERS), 6)
        raw["decisions"] = [dict(reversed(list(d.items()))) for d in reversed(raw["decisions"])]
        raw["victory"] = dict(reversed(list(raw["victory"].items())))
        second = rules.resolve(raw, POWERS, 6)
        self.assertEqual(json.dumps(first,allow_nan=False),json.dumps(second,allow_nan=False))
        raw["decisions"][0]["default"] = "loss"
        raw["victory"].clear()
        self.assertEqual(first,second)
        self.assertEqual(first["origin"],"synthetic")
        self.assertTrue(first["unsupported"])

    def test_full_horizon_has_no_implicit_losses_or_victory(self):
        plan = spec(inactive=["south","west"])
        state = rules.opening(plan)
        rules.validate_state(plan,state,0)
        for m in range(1,7):
            state,log = settle(plan,state,cash={"north":-1e9})
            self.assertEqual(state["ended"],m==6)
            self.assertEqual(state["active"],["north"])
            self.assertEqual(log["decisions"],[])
            self.assertEqual(log["removed"],[])
        self.assertEqual((state["reason"],state["date"]),("horizon","1911-04"))

    def test_time_limit_and_terminal_priority(self):
        for settings,reason in (({},"time_limit"), (dict(victory=dict(cash_at_least=100)),"victory"),
                                (dict(focus="north",decisions=[decision("north",1)]),"defeat")):
            plan=spec(max_months=1,**settings)
            state,_=settle(plan,rules.opening(plan))
            self.assertEqual(state["reason"],reason)
            self.assertEqual(state["settled"],list(POWERS))
            with self.assertRaises(ValueError):
                rules.before_month(plan,state,2,{})
        plan=spec(max_months=6)
        state=rules.opening(plan)
        for _ in range(6):
            state,_=settle(plan,state)
        self.assertEqual(state["reason"],"horizon")

    def test_objectives_combine_and_joint_winners_are_sorted(self):
        plan=spec(victory=dict(cash_at_least=100,delivered_at_least=1))
        state,_=settle(plan,rules.opening(plan),cash={"south":99},delivered={"south":1})
        self.assertFalse(state["ended"])
        state,_=settle(plan,state,delivered={"west":1,"north":1})
        self.assertEqual(state["winners"],["north","west"])
        self.assertEqual(state["reason"],"victory")
        with self.assertRaisesRegex(ValueError,"campaign end"):
            rules.before_month(plan,state,3,{})
        with self.assertRaisesRegex(ValueError,"campaign end"):
            rules.after_month(plan,state,3,"1911-01",[],[])

    def test_focus_loss_or_opponent_wins(self):
        plan=spec(focus="north",victory=dict(delivered_at_least=1))
        state,_=settle(plan,rules.opening(plan),delivered={"south":1})
        self.assertEqual((state["reason"],state["cause"]),("defeat","opponent_qualified"))
        self.assertEqual(state["active"],list(POWERS))
        self.assertEqual(state["winners"],["south"])
        plan=spec(focus="north",decisions=[decision("north",1)],victory=dict(cash_at_least=100))
        state,_=settle(plan,rules.opening(plan))
        self.assertEqual((state["reason"],state["cause"]),("defeat","focus_eliminated"))
        self.assertEqual(state["winners"],["south","west"])

    def test_negative_cash_streak_resets_on_equality(self):
        plan=spec(cash_loss=dict(below=0,months=2))
        state=rules.opening(plan)
        for value,expected in ((-1,1),(0,0),(-1,1),(-2,2)):
            state,log=settle(plan,state,cash={"north":value})
            self.assertEqual(state["loss_streak"]["north"],expected)
        self.assertEqual(state["inactive"],["north"])
        self.assertEqual(log["removed"],[dict(nation="north",cash_loss=True,decisions=[])])
        state,_=settle(plan,state)
        self.assertEqual(state["settled"],["south","west"])
        self.assertEqual(state["loss_streak"]["north"],2)

    def test_zero_survivors_multiple_causes_and_same_close(self):
        plan=spec(focus="north",cash_loss=dict(below=1,months=1),victory=dict(last_active=True),
                  decisions=[decision(n,1) for n in POWERS])
        state,log=settle(plan,rules.opening(plan),cash={"north":0})
        self.assertEqual(state["active"],[])
        self.assertEqual(state["settled"],list(POWERS))
        self.assertEqual(state["winners"],[])
        self.assertEqual(state["reason"],"no_survivors")
        self.assertEqual(len(log["removed"]),3)
        self.assertEqual(log["removed"][0],dict(nation="north",cash_loss=True,decisions=["decide_north"]))

    def test_skips_are_one_per_event_for_both_transfer_directions(self):
        plan=spec(inactive=["west"])
        state=rules.opening(plan)
        for payer,recipient in (("north","west"), ("west","north")):
            payment=dict(id="fee",kind="transfer",nation=payer,to=recipient,amount=20)
            order=dict(id="order",kind="order",nation="west")
            local=dict(id="stay",kind="war",nation="south")
            events=dict(north=[payment],west=[payment,order],south=[local])
            active,skipped=rules.before_month(plan,state,1,events)
            self.assertEqual(active,{"south":[local]})
            self.assertEqual([r["id"] for r in skipped],["fee","order"])
            self.assertEqual(skipped[0]["inactive"],["west"])
            _,log=settle(plan,state,events=events)
            self.assertEqual(log["skipped_events"],skipped)
            for bad in ({"north":[payment]},dict(events,north=[payment,payment]),
                        dict(events,north=[dict(payment,amount=25)])):
                with self.assertRaises(ValueError):
                    rules.before_month(plan,state,1,bad)

    def test_example_resumes_decisions_once_and_excludes_later_orders(self):
        raw=example()
        plan=rules.resolve(raw["lifecycle"],POWERS,raw["months"])
        scheduled=schedule(raw)
        state,first=settle(plan,rules.opening(plan),events=scheduled[1])
        self.assertEqual((first["decisions"][0]["origin"],first["decisions"][0]["response"]),("choice","no_op"))
        events,skipped=rules.before_month(plan,state,2,scheduled[2])
        self.assertEqual(events,scheduled[2])
        self.assertEqual(skipped,[])
        state,second=settle(plan,state,events=scheduled[2])
        self.assertEqual([d["origin"] for d in second["decisions"]],["default","default"])
        self.assertEqual(state["active"],["north","west"])
        checkpoint=json.loads(json.dumps(state,allow_nan=False))
        final,last=settle(plan,state,delivered={"north":1},events=scheduled[3])
        self.assertEqual((final,last),settle(plan,checkpoint,delivered={"north":1},events=scheduled[3]))
        self.assertEqual(last["decisions"][0]["origin"],"inactive")
        self.assertIsNone(last["decisions"][0]["response"])
        self.assertEqual(final["reason"],"victory")
        self.assertEqual(final["winners"],["north"])
        self.assertEqual(final["settled"],["north","west"])
        self.assertEqual([e["id"] for e in last["skipped_events"]],["cancelled_payment"])
        with self.assertRaises(ValueError):
            rules.before_month(plan,checkpoint,2,scheduled[2])
        with self.assertRaises(ValueError):
            rules.before_month(plan,final,4,scheduled[4])

    def test_invalid_configurations(self):
        one=decision("north",1)
        for invalid in (None, [], dict(unknown=True), dict(inactive=list(POWERS)), dict(inactive=["north"]*2),
                        dict(max_months=True),dict(max_months=7),dict(inactive=["north"],focus="north"),
                        dict(focus="other"),dict(victory={}),dict(victory=dict(last_active=1)),
                        dict(victory=dict(cash_at_least=float("inf"))),dict(victory=dict(delivered_at_least=0)),
                        dict(cash_loss=dict(months=0,below=0)),dict(cash_loss=dict(months=1,below=float("nan"))),
                        dict(decisions=[one,one]),dict(decisions=[dict(one,choice="victory")]),
                        dict(decisions=[dict(one,nation="x")]),dict(decisions=[dict(one,cash=99)]),
                        dict(decisions=[dict(one,default="grant")]),dict(decisions=[None]),
                        dict(max_months=1,decisions=[dict(one,month=2)])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                rules.resolve(invalid,POWERS,6)

    def test_bad_batch_or_checkpoint_cannot_reactivate_a_power(self):
        plan=spec(decisions=[decision("south",1)])
        state,_=settle(plan,rules.opening(plan))
        for invalid in (dict(month=2),dict(inactive=[]),dict(ended=True),dict(cause="unknown"),
                        dict(active=list(POWERS),inactive=[]),dict(settled=["west","north"]),
                        dict(winners=["south"]),dict(loss_streak=dict.fromkeys(POWERS,1))):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                rules.validate_state(plan,dict(state,**invalid),1)
        rows=[dict(month=2,nation=n,cash=0,delivered=0) for n in state["active"]]
        for bad in (rows[:-1],rows[:1]*2, [rows[0],dict(rows[1],nation="south")],
                    [rows[0],dict(rows[1],month=True)], [rows[0],dict(rows[1],cash=float("nan"))],
                    [rows[0],dict(rows[1],delivered=False)]):
            with self.assertRaises(ValueError):
                rules.after_month(plan,state,2,"1910-12",bad,[])
        with self.assertRaises(ValueError):
            rules.after_month(plan,state,2,"1911-01",rows,[])
        with self.assertRaises(ValueError):
            rules.after_month(plan,state,2,"1910-12",rows,[{}])


if __name__=="__main__":
    unittest.main()
