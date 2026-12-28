"""ECO-05. Entirely invented 1920 decisions, displays and file stand-ins."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from itertools import combinations
import json
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

from campaign import transport_sequence as study
from campaign.fleet import single as f
if __package__:
    from .test_income_calibration import generated
else:
    from test_income_calibration import generated


def pin(turn):
    return sha256(("generated_hard"+(str(turn) if turn else "")).encode()).hexdigest()


def fixture(legs=3):
    # Generate a complete major relation matrix without any campaign input.
    _,_,first,second = generated("hard")
    for raw in (first,second):
        raw[18] = []
        for name in study.timing.NAMES:
            if name not in ("italy","spain"):
                p = deepcopy(raw[6][1])
                p[1] = name.encode()
                raw[6].append(p)
        raw[15] = [[None,a[1],b[1],0,False,0,0,0,0,0,0,False] for a,b in combinations(raw[6],2)]
        p = raw[6][0]
        p[7],p[14] = f(6e9),f(.02)
    captures = [first,second]
    doc = dict(study.template(),first_eligible=True,uninterrupted=True,
               baseline_hash=pin(1),initial_issues=[])
    # Reference C changes for 700 billion. Keep expected stocks independent
    # of the scorer so that a changed update order breaks the tests.
    low = .9960356950759888
    for turn,(order,change,c,loss) in enumerate(
            ((-.10,-.40,low,0.),(0.,0.,low,.1),(.25,.99,1.00597083568573,.1))[:legs],2):
        save = deepcopy(captures[-1])
        save[5] = [turn]
        p = save[6][0]
        p[7],p[27],p[30],p[31] = f(p[7]-50e6),f(loss),f(order),c
        doc["actions"].append(dict(status="committed",projected_pp=[change,.01],
                                   arrival_hash=pin(turn),issues=[]))
        captures.append(save)
    return doc,captures


def screens():
    other = {key:[0,1] for key in study.shipping.OTHER}
    other.update(upkeep=[85_000_000,10],training=[100_000_000,100],research=[250_000_000,100])
    zero = dict(fee=[387_851_200,100],direct=[167_795_800,100],total=[990_647_000,100],other=other)
    minimum = dict(deepcopy(zero),fee=[0,1],total=[602_795_800,100])
    return dict(politics_gdp=[642_600_000_000,100_000],naval_percent=[5.753,.001],
                zero=zero,minimum=minimum,restored=deepcopy(zero))


class Sequence(TestCase):
    def test_recommendations_depend_only_on_existing_boundaries(self):
        for count,q in enumerate((-.1,0.,.25)):
            report = study.assess(*fixture(count))
            self.assertEqual(report["next_order"]["target_order"],q)
            self.assertFalse(report["complete_quiet_path"])
            self.assertEqual(len(report["transitions"]),count)
        self.assertEqual(study.recommend(2,.996)["projected_pp_if_quiet"],[0.,0.])
        self.assertIsNone(study.recommend(4,1.))
        with self.assertRaises(ValueError):
            study.recommend(3,.98)

    def test_bounded_binary32_changes_and_safety_buffer(self):
        for capacity in (1.,f(.99),f(.996),f(.9989)):
            for q in (-.1,0.,.1,.25,.45,1.,-1.):
                lo,hi = study.projection(capacity,q)
                for n in (1e11,1.35e11,4.999999e11,5e11,5.000001e11,7e11,8.2e11,1e12):
                    value = study.timing.capacity_quote(capacity,q,n)
                    self.assertTrue(lo<=value<=hi)
            if capacity<1:
                goal = study.recommend(3,capacity)
                self.assertGreaterEqual(goal["capacity_if_quiet"][0],1.002)
                self.assertLess(study.projection(capacity,goal["target_order"]-.05)[0],1.002)

    def test_three_observations_leave_a_genuine_tie(self):
        doc,states = fixture()
        before = deepcopy((doc,states))
        result = study.assess(doc,states)
        self.assertEqual((doc,states),before)
        self.assertEqual(result["matching_prefix"],["inherited","retain_while_low"])
        self.assertTrue(result["complete_quiet_path"])
        self.assertIsNone(result["next_order"])
        self.assertIsNone(result["april_quote"])
        self.assertIsNone(result["may_zero_direct_compatible"])
        self.assertFalse(result["settlement_verified"])
        self.assertFalse(result["verified_game_replay"])
        self.assertIsNone(result["observed_payment"])
        self.assertIsNone(result["internal_release_observed"])
        dip,hold,recover = result["transitions"]
        self.assertEqual(dip["predicted_loss"]["closing"],f(.1))
        self.assertEqual(hold["stored_change"],f(.1))
        self.assertEqual(recover["stored_change"],0.)
        self.assertTrue(recover["offsetting_steps_compatible"])
        self.assertEqual(recover["predicted_loss"]["exclusive"],0.)
        self.assertEqual(recover["predicted_loss"]["inherited"],f(.1))
        encoded = json.dumps(result,allow_nan=False)
        self.assertNotIn("generated_hard",encoded)
        self.assertNotIn(pin(1),encoded)

    def test_cancellation_is_not_a_month_or_a_confirmed_order(self):
        doc,states = fixture(0)
        doc["actions"].append(dict(status="cancelled",arrival_hash=None,issues=[],projected_pp=[-.40,.01]))
        result = study.assess(doc,states)
        self.assertFalse(result["actions"][0]["advanced"])
        self.assertEqual(result["transitions"],[])
        self.assertEqual(result["next_order"]["stage"],"dip")
        doc["actions"][0]["arrival_hash"] = pin(2)
        with self.assertRaises(ValueError):
            study.assess(doc,states)
        doc,states = fixture(1)
        states[2][6][0][30:32] = [0.,1.]
        result = study.assess(doc,states)
        self.assertIn("order_or_crossing_missed",result["interruptions"])
        self.assertIsNone(result["next_order"])
        self.assertIsNone(result["matching_prefix"])

    def test_realized_opposite_or_unexplained_change_blocks_inference(self):
        for issue in ("wrong_direction","damage","hidden_order","forced","unverified","new_event"):
            doc,states = fixture()
            if issue=="wrong_direction":
                doc["actions"][0]["projected_pp"] = [.4,.01]
            elif issue=="damage":
                states[2][6][0][28] = f(.0045)
            elif issue=="hidden_order":
                states[2][6][0][31] = f(.9979)
            elif issue=="forced":
                doc["actions"][0]["status"] = "forced"
            elif issue=="unverified":
                doc["actions"][0]["issues"] = None
            else:
                states[2][18] = [[None,b"decision",b"italy",True,[2],None,None,None]]
            with self.subTest(issue=issue):
                report = study.assess(doc,states)
                self.assertTrue(report["interruptions"])
                self.assertIsNone(report["next_order"])
                self.assertIsNone(report["matching_prefix"])
                self.assertIsNone(report["transitions"][-1]["matching_this_arrival"])

    def test_challenge_reference_and_keep_last_quiet_prefix(self):
        for i,stock,expected in ((2,.1,["closing"]),(4,0,["exclusive"])):
            doc,states = fixture(i-1)
            states[i][6][0][27] = f(stock)
            result = study.assess(doc,states)
            self.assertEqual(result["matching_prefix"],expected)
            self.assertIn("reference_loss_miss",result["interruptions"])
            self.assertIsNone(result["next_order"])
        doc,states = fixture()
        doc["actions"][-1]["issues"] = ["transfer"]
        result = study.assess(doc,states)
        self.assertEqual(result["matching_prefix"],["inherited","exclusive","retain_while_low"])
        self.assertIsNone(result["transitions"][-1]["predicted_loss"])

    def test_unrelated_change_or_conflict_pauses(self):
        for edit in (lambda z:z[15][0].__setitem__(3,-100),lambda z:z[24].append(["unresolved"]),
                     lambda z:z[6][0].__setitem__(26,.5),lambda z:z[6][0].__setitem__(7,-500.),
                     lambda z:z[6][0].__setitem__(49,True),lambda z:z[9][0].__setitem__(9,True)):
            doc,states = fixture(0)
            edit(states[1])
            result = study.assess(doc,states)
            self.assertTrue(result["interruptions"])
            self.assertIsNone(result["next_order"])

    def test_previews_share_one_annual_basis_and_never_show_payment(self):
        doc,states = fixture()
        doc.update(april=screens(),may_direct=[0,1])
        result = study.assess(doc,states)
        april = result["april_quote"]
        self.assertTrue(april["restored"])
        self.assertEqual(april["status"],"one charge compatible")
        self.assertEqual(april["compatible_copies"],[1])
        self.assertTrue(result["may_zero_direct_compatible"])
        self.assertFalse(result["settlement_verified"])
        doc["may_direct"] = [100,1]
        self.assertIn("recovered_direct_conflict",study.assess(doc,states)["interruptions"])

    def test_conflicting_missing_or_overprecise_views(self):
        for problem in ("other","restored","missing","bad_price","precision"):
            doc,states = fixture(2)
            q = doc["april"] = screens()
            if problem=="other":
                q["minimum"]["other"]["upkeep"] = [80_000_000,10]
            elif problem=="restored":
                q["restored"]["fee"] = [380_000_000,100]
            elif problem=="missing":
                q["restored"] = None
            elif problem=="bad_price":
                for screen in ("zero","minimum","restored"):
                    q[screen]["direct"] = [15_000_000,10]
            else:
                q["politics_gdp"][1] = 1
                with self.assertRaises(ValueError):
                    study.assess(doc,states)
                continue
            with self.subTest(problem=problem):
                result = study.assess(doc,states)
                self.assertTrue(result["interruptions"])
                self.assertIsNone(result["next_order"])

    def test_preview_failure_stops_before_existing_recovery(self):
        for reason in ("missing","changed","conflict"):
            doc,states = fixture()
            q = doc["april"] = screens()
            doc["may_direct"] = [0,1]
            if reason=="missing":
                q["restored"] = None
            elif reason=="changed":
                q["restored"]["fee"] = [380_000_000,100]
            else:
                q["minimum"]["other"]["training"] = [50_000_000,10]
            with self.subTest(reason=reason):
                report = study.assess(doc,states)
                self.assertEqual(report["matching_prefix"],["inherited","exclusive","retain_while_low"])
                self.assertIsNone(report["may_zero_direct_compatible"])
                self.assertIsNone(report["transitions"][-1]["predicted_loss"])
                self.assertIsNone(report["actions"][-1]["target_order"])
                self.assertIn("after_interruption",report["interruptions"])
                self.assertEqual(report["stocks"][-1]["turn"],4)

    def test_roster_and_yard_changes(self):
        for reason in ("duplicate","empty","new","yard","pause","submarine"):
            doc,states = fixture()
            s = states[2]
            v = deepcopy(s[13][0])
            if reason=="yard":
                s[6][0][21:24] = [10,10,200.]
            elif reason=="pause":
                s[13][0][68] = True
            elif reason=="submarine":
                s[14].append(v[:-1])
            else:
                if reason=="new":
                    v[1],v[66] = b"new",2
                if reason=="empty":
                    v[1] = b""
                s[13].append(v)
            with self.subTest(reason=reason):
                if reason in ("duplicate","empty","submarine"):
                    with self.assertRaises(ValueError):
                        study.assess(doc,states)
                else:
                    result = study.assess(doc,states)
                    self.assertFalse(result["complete_quiet_path"])
                    self.assertIsNone(result["matching_prefix"])

    def test_natural_completion_cannot_reverse(self):
        doc,states = fixture()
        for i,s in enumerate(states):
            v = deepcopy(s[13][0])
            v[1],v[66] = b"previous", (2,11,11,1,1)[i]
            s[13].append(v)
        self.assertTrue(study.assess(doc,states)["complete_quiet_path"])
        states[-1][13][-1][66] = 2
        self.assertIn("fleet_changed",study.assess(doc,states)["interruptions"])

    def test_unknown_lines_are_never_assumed_zero(self):
        doc,states = fixture(2)
        doc["april"] = screens()
        doc["april"]["zero"]["other"]["fuel"] = None
        report = study.assess(doc,states)
        self.assertEqual(report["april_quote"]["missing"],["zero.fuel"])
        self.assertIn("restoration_unverified",report["interruptions"])
        self.assertIsNone(report["next_order"])
        doc["april"] = dict(screens(),minimum=None,restored=None)
        observed = study.assess(doc,states)["april_quote"]
        self.assertFalse(observed["paired"])
        self.assertIsNone(observed["restored"])

    def test_detached_pins_before_decode_and_continuity(self):
        doc,states = fixture(1)
        source = generated("hard")[0]
        index = iter(states)
        with patch.object(study.income,"_metadata",return_value=(Path("study"),source,{})), \
                patch.object(study.playtest,"plain"),patch.object(Path,"read_text",return_value="b"*64), \
                patch.object(study.snapshot,"opening_file",return_value=(b"generated_hard",pin(0))), \
                patch.object(study.snapshot,"unpack",side_effect=lambda raw:next(index)) as decode, \
                patch.object(Path,"open",side_effect=lambda *a:BytesIO(next(blobs))):
            blobs = iter((b"generated_hard1",b"generated_hard2"))
            result = study.detached("study","a"*64,"registry",doc)
            self.assertEqual(result["next_order"]["stage"],"hold")
            decode.reset_mock()
            doc["actions"][0]["arrival_hash"] = "b"*64
            with self.assertRaisesRegex(ValueError,"Excluded"):
                study.detached("study","a"*64,"registry",doc)
            decode.assert_not_called()
            doc["actions"][0]["arrival_hash"] = pin(2)
            blobs,index = iter((b"swapped",)),iter(states)
            with self.assertRaisesRegex(ValueError,"Changed arrival"):
                study.detached("study","a"*64,"registry",doc)
            self.assertEqual(decode.call_count,1)

    def test_wrong_split_status_month_or_identity(self):
        for edit in (lambda d,s:d.update(split="holdout"),lambda d,s:d.update(first_eligible=1),
                     lambda d,s:d.update(uninterrupted=False),lambda d,s:s.pop(),
                     lambda d,s:s[1].__setitem__(5,[2]),lambda d,s:s[1].__setitem__(27,0),
                     lambda d,s:s[1].__setitem__(32,0),lambda d,s:s[1][13][0].__setitem__(1,b"other"),
                     lambda d,s:s[1][6][0].__setitem__(30,.0001),
                     lambda d,s:d["actions"][0].update(arrival_hash=pin(1)),
                     lambda d,s:d["actions"][0].update(arrival_hash=None)):
            d,s = fixture()
            edit(d,s)
            with self.assertRaises(ValueError):
                study.assess(d,s)


if __name__=="__main__":
    main()
