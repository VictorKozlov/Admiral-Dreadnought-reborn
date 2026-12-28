"""ECO-16. Forward growth, independent controls, sign and timing checks."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from math import inf,nan
from unittest import TestCase
from unittest.mock import patch

from campaign import national_transition as growth, player_settlement, settlement1920
from campaign.fleet import single as f


def january():
    """Build the input from the isolated opening. Do not request any later rows."""
    original = player_settlement.load_example()
    x = player_settlement.report(original,until=0)["checkpoint"]["state"]
    site = growth.profile(1920,"normal")
    return dict(site,year=1920,turn=0,annual=x["annual"],regional_income=7*x["regional_base"],
                national_stock=x["national_stock"],wealth=x["wealth"],raw_growth=x["raw_growth"],
                capacity=x["capacity"],loss_income=x["loss_income"],loss_gdp=0)


class NationalTransition(TestCase):
    def test_frozen_opening_prediction_and_exact_bridge(self):
        o = january()
        untouched = deepcopy(o)
        with patch.object(growth,"read",side_effect=AssertionError("Second input requested")):
            predicted = growth.advance(o)
            self.assertEqual(growth.initial_raw(o),o["raw_growth"])
        self.assertEqual(o,untouched)
        self.assertEqual(predicted["state"],712497233920)
        self.assertEqual(predicted["previous_effective"],.00542608555406332)
        self.assertEqual(predicted["raw_growth"],.006423830520361662)
        self.assertEqual(predicted["effective"],.008123830892145634)
        self.assertEqual(predicted["national_stock"],31073652)
        self.assertEqual(predicted["growth_adjustment"],f(.0005))
        self.assertEqual(predicted["dated_base"],3824999936)
        date = growth._step(o,calendar_growth=True)
        self.assertEqual(date["national_stock"],20746152)
        self.assertEqual(predicted["national_stock"]-date["national_stock"],10327500)
        legacy = player_settlement.report(player_settlement.load_example(),until=1)
        self.assertEqual(legacy["rows"][0]["closing"]["national_stock"],20754776)
        self.assertEqual(legacy["rows"][0]["closing"]["cash"],4143426560)

    def test_complete_released_controls(self):
        doc = growth.report()
        self.assertEqual((doc["campaigns"],len(doc["rows"])),(3,16))
        self.assertFalse(doc["holdout_eligible"] or doc["verified_game_replay"])
        self.assertTrue(all(x["previous_effective_error"]==0 for x in doc["rows"]))
        self.assertEqual([x["initial_raw_error"] for x in doc["rows"] if x["departure"]==1],[0]*9)
        names = ("installed","calendar_growth","persist_raw","saved_offset","old_state",
                 "previous_clock","unit_draw","rounded_product")
        observed = doc["comparisons"]
        self.assertEqual([observed[n]["stock_matches"] for n in names],[16,7,0,0,0,0,0,13])
        self.assertEqual(observed["installed"]["raw_matches"],16)
        for row in doc["rows"]:
            equivalent = row["nation"]=="japan" or row["campaign"]=="1890-normal"
            self.assertEqual(row["residuals"]["calendar_growth"]["stock_error"]==0,equivalent)
            low,high = row["annual_sensitivity"]["national_stock"]
            self.assertTrue(low<=row["observed_stock"]<=high)
            self.assertLessEqual(high-low,16)

    def test_altered_outcome_never_changes_prior_prediction(self):
        def normal():
            return next(x for x in growth.report()["rows"]
                        if x["campaign"]=="1920-normal" and x["nation"]=="italy")
        before = normal()
        revised = settlement1920.evidence()
        arrival = revised["arms"]["normal"][1]
        arrival.update(raw=-.003,stock=arrival["stock"]+10000,regional=0,funds=0,gdp=1)
        with patch.object(settlement1920,"evidence",return_value=revised):
            after = normal()
        self.assertEqual(before["projection"],after["projection"])
        self.assertEqual(after["residuals"]["installed"]["stock_error"],-10000)

    def test_only_opening_and_annual_inputs_are_accepted(self):
        o = january()
        for unknown in ("arriving_stock","next_raw","cycle_offset","previous_effective_witnesses",
                        "outcome","cash","growth_delta","oil","war","blockade","observed"):
            with self.assertRaises(ValueError):
                growth.advance(dict(o,**{unknown:0}))
        for k,v in (("turn",True),("turn",11),("growth_multiplier",-1),("income_mod",[]),
                    ("growth_mod",[.1]*6),("wealth",nan),("capacity",inf),("annual",1e5),
                    ("regional_income",o["annual"]),("national_stock",-9e9),
                    ("difficulty_scale",1.2),("loss_income",.501),("loss_gdp",1.1),("year",1901)):
            with self.assertRaises(ValueError):
                growth.advance(dict(o,**{k:v}))
        for k in o:
            with self.assertRaises(ValueError):
                growth.advance({a:b for a,b in o.items() if a!=k})
        with self.assertRaises(ValueError):
            growth.initial_raw(dict(o,turn=1))
        with self.assertRaises(ValueError):
            growth.profile(1890,"hard")

    def test_weight_zero_default_and_negative_rates(self):
        o = january()
        self.assertEqual(growth.advance(dict(o,growth_multiplier=0)),growth.advance(dict(o,growth_multiplier=1)))
        o.update(raw_growth=-.005,growth_mod=[-.02]*6)
        r = growth.advance(o)
        self.assertLess(r["regional_delta"],0)
        self.assertLess(r["national_delta"],0)
        self.assertLess(r["investment_annual"],r["posting_annual"])
        self.assertLess(r["posting_annual"],o["annual"])
        self.assertEqual(growth._move(-.7,.7),f(-.7+1))
        self.assertEqual(growth._move(.7,-.7),f(.7-1))

    def test_loss_threshold_and_sign_channels(self):
        o = january()
        below,above = 1-2**-24,1+2**-23
        for c in (1,above):
            self.assertEqual(growth.advance(dict(o,capacity=c)),
                             growth.advance(dict(o,capacity=c,loss_income=.5,loss_gdp=1)))
        a = growth.advance(dict(o,capacity=below))
        b = growth.advance(dict(o,capacity=below,loss_income=.5))
        self.assertEqual(a["previous_effective"],b["previous_effective"])
        self.assertLess(b["state"],a["state"])
        self.assertGreater(b["raw_growth"],a["raw_growth"])
        c = growth.advance(dict(o,capacity=below,loss_gdp=1))
        self.assertLess(c["previous_effective"],a["previous_effective"])
        self.assertGreater(growth.effective(-.005,below,1),growth.effective(-.005,below,0))
        self.assertEqual(growth.effective(0,0,0),f(-.002))
        self.assertEqual(growth.effective(0,2,0),growth.effective(0,1,0))

    def test_age_modifier_and_national_base_are_independent(self):
        o = january()
        current = growth.advance(o)
        o["growth_mod"][3] = .01
        self.assertEqual(growth.advance(o),current)
        self.assertNotEqual(growth.initial_raw(o),o["raw_growth"])
        o["income_mod"][3] = .8
        changed = growth.advance(o)
        self.assertEqual(changed["raw_growth"],current["raw_growth"])
        self.assertEqual(changed["dated_base"],3599999744)
        self.assertNotEqual(changed["national_stock"],current["national_stock"])

    def test_modified_release_rejected_and_cli_is_pure(self):
        doc = growth.release()
        doc["openings"]["1920-normal"]["italy"]["growth_multiplier"] += .000001
        with patch.object(growth,"read",return_value=doc),self.assertRaises(ValueError):
            growth.profile(1920,"normal")
        o = january()
        stdout = StringIO()
        with patch("sys.argv",["growth","input.json"]),patch.object(growth,"read",return_value=o),redirect_stdout(stdout):
            growth.main()
        self.assertEqual(json.loads(stdout.getvalue()),growth.advance(o))
