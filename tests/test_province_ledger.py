"""Independent small cases for eligibility, ordered arithmetic and identification."""
from dataclasses import replace
from itertools import product
from math import fsum
from unittest import TestCase

from campaign import province_ledger as model
from campaign.fleet import single as f
from campaign.transport_timing import _bits, _value


PLAIN = model.Region("delta","one",True,True,(),1890,1.,1.,0.,.01)
UNIT = model.Support(1.,1.)


class ProvinceLedger(TestCase):
    def test_ownership_and_ports_are_independent_manifests(self):
        a,b = PLAIN,replace(PLAIN,key="ridge",owner="two",ports=("x","y"))
        owners = {"delta":"one","ridge":"two"}
        links = {"x":"ridge","y":"ridge"}
        self.assertEqual(model.roster((a,b),owners,links),{"delta":a,"ridge":b})
        for rows in ([b],[a,b,a],[replace(a,owner="two"),b],[a,replace(b,ports=("x",))],
                     [replace(a,ports=("x",)),b],[a,replace(b,ports=("x","x","y"))]):
            with self.assertRaises(ValueError):
                model.roster(rows,owners,links)
        with self.assertRaises(ValueError):
            model.roster((a,b),{"ridge":"two"},links)
        with self.assertRaises(ValueError):
            model.midpoint([a,b])

    def test_incomplete_or_nonfinite_inputs_fail(self):
        for field,bad in (("key",""),("owner",None),("placed",None),("major",1),("year",1891),
                          ("ports",[1]),("active_oil",-1),("initial",float("nan")),
                          ("effective",True),("advance",101),("stock",.1)):
            with self.assertRaises(ValueError):
                replace(PLAIN,**{field:bad})
        for low,high in ((.89,1.),(1.01,1.),(.95,1.03),(1.,1.2)):
            with self.assertRaises(ValueError):
                model.Support(low,high)
        with self.assertRaises(ValueError):
            model.exposure([PLAIN],{})
        with self.assertRaises(ValueError):
            model.constrain(PLAIN,UNIT,.1)

    def test_excluded_and_zero_growth_distinct_from_missing(self):
        for kwargs in (dict(major=False),dict(placed=False),dict(effective=0.)):
            row = replace(PLAIN,stock=17.,**kwargs)
            self.assertEqual(model.forecast(row),dict(eligible="effective" in kwargs,low=17.,high=17.,certain=17.))
            self.assertEqual(model.constrain(row,model.Support(),17.),model.Support())
            self.assertIsNone(model.constrain(row,model.Support(),18.))
        steady = replace(PLAIN,stock=17.,effective=0.)
        self.assertEqual(model.exposure([steady],{steady.key:UNIT})["stock_rounding_bound"],0)

    def test_time_order_clips_each_posting(self):
        for rate,expected in ((.01,1e6),(1.,1e7),(-1.,-5e5),(-.001,-100000.0078125)):
            self.assertEqual(model.forecast(replace(PLAIN,effective=rate),UNIT)["certain"],expected)
        # Dated production is 7 * $100m. Add the carried stock and oil once.
        row = replace(PLAIN,year=1920,stock=5_000_000.,active_oil=1_000.)
        self.assertEqual(model.reprice([row],{row.key:UNIT},0.,0.)["low"]["regional"],718e6)
        self.assertEqual(model.forecast(row,UNIT)["certain"],12_180_000.)
        self.assertEqual(model.forecast(replace(row,ports=("a","b","c")),UNIT),model.forecast(row,UNIT))

    def test_front_only_after_completed_advance(self):
        before = model.forecast(PLAIN,UNIT)
        damage = model.after_front(UNIT,0.,12.)
        self.assertEqual(model.forecast(PLAIN,UNIT),before)
        self.assertEqual(model.after_front(damage,12.,10.),damage)
        r = replace(PLAIN,advance=12.)
        self.assertEqual(model.reprice([r],{"delta":damage},0.,0.)["low"]["regional"],96_824_000.)
        self.assertEqual(model.reprice([r],{"delta":UNIT},0.,0.)["low"]["regional"],98_800_000.)
        mild = model.after_front(UNIT,8.,9.)
        self.assertEqual(model.reprice([PLAIN],{"delta":mild},0.,0.)["low"]["regional"],99e6)

    def test_one_ulp_gap_cannot_be_filled_by_interpolation(self):
        row = replace(PLAIN,initial=1.5,effective=.1)
        support = model.Support(1.,_value(_bits(1.)+1))
        self.assertEqual(model.forecast(row,support),dict(eligible=True,low=15e6,high=15_000_002.,certain=None))
        self.assertIsNone(model.constrain(row,support,15_000_001.))
        self.assertEqual(model.constrain(row,support,15e6),UNIT)

    def test_discrete_inversion_matches_enumeration_both_signs(self):
        factors = [_value(i) for i in range(_bits(1.)-16,_bits(1.)+17)]
        prior = model.Support(factors[0],factors[-1],(2.,.75))
        for rate in (.0035,-.0035,0.,.3,-.1):
            row = replace(PLAIN,effective=rate,stock=1e6)
            outputs = {}
            for x in factors:
                fixed = model.Support(x,x,prior.damage)
                value = model.forecast(row,fixed)["certain"]
                outputs.setdefault(value,[]).append(x)
            predicted = model.forecast(row,prior)
            self.assertEqual((predicted["low"],predicted["high"]),(min(outputs),max(outputs)))
            for value,matches in outputs.items():
                self.assertEqual(model.constrain(row,prior,value),
                                 model.Support(min(matches),max(matches),prior.damage))

    def test_rounding_budget_includes_both_operations(self):
        r = replace(PLAIN,initial=1.2,stock=143629.,effective=.00317)
        self.assertEqual(model.forecast(r,UNIT)["certain"],524484.375)
        self.assertIsNone(model.constrain(r,UNIT,524484.375,one_round=True))
        self.assertEqual(model.constrain(r,UNIT,524484.3125,one_round=True),UNIT)
        for rate in (r.effective,-r.effective,-1.,1.):
            rows = [replace(r,effective=rate,key=str(i),initial=v) for i,v in enumerate((.3,1.2,6.7))]
            bounds = model.exposure(rows,{z.key:model.Support() for z in rows})
            for choices in product((model.LOW,1.,model.HIGH),repeat=3):
                amounts = [model._income(z,x,()) for z,x in zip(rows,choices)]
                local = fsum(model.forecast(z,model.Support(x,x))["certain"]-z.stock
                             for z,x in zip(rows,choices))
                aggregate = fsum(amounts)*max(f(-.005),min(f(rate),f(.1)))
                self.assertLessEqual(abs(local-aggregate),bounds["stock_rounding_bound"])
                self.assertLessEqual(bounds["low"],local)
                self.assertGreaterEqual(bounds["high"],local)

    def test_summation_narrows_after_last_province_and_separates_allies(self):
        prices = model.annual([1e8,4.,4.],1e6,1e6,1890)
        self.assertEqual(prices,dict(regional=100000008.,national=1e6,allied=150000.,annual=101150008.))
        self.assertEqual(f(f(1e8+4)+4),1e8)
        hard = model.annual([1e8,4.,4.],1e6,1e6,1920,1.15)
        self.assertEqual(hard["annual"],f(f(prices["annual"]*7)*f(1.15)))
        for k in ("regional","national","allied"):
            self.assertEqual(hard[k],prices[k])
