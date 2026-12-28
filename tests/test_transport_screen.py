from copy import deepcopy
from pathlib import Path
import json
import unittest

from campaign.transport_timing import loss_step
from tools import transport_screen as s


class Screening(unittest.TestCase):
    def save(self, month, capacity, loss, *, gdp=0.):
        state=[None]*35
        state[1],state[3],state[5],state[24],state[34]=53,1890,[month],[],1
        state[6]=[]
        for name in sorted(s.series.MAJORS):
            row=[None]*60
            row[1]=name.encode("ascii")
            row[27],row[28],row[31]=0.,0.,1.
            if name=="usa":
                row[27],row[28],row[31]=loss,gdp,capacity
            state[6].append(row)
        return state

    def test_recovery_can_coincide_with_increasing_loss(self):
        increased=loss_step(.9,0.)
        saves=[self.save(0,1.,0.),self.save(1,.9,0.),self.save(2,1.,increased)]
        run=dict(start=1,mode="mixed",completed_maps=3,admitted=True)
        row=s.survey(run,iter(saves))
        self.assertEqual(row["country_months"],20)
        self.assertEqual(row["counts"],dict(below_capacity=1,increased_income_loss=1,recoveries=1,recovered_with_rising_loss=1,
                                           gdp_stock_changes=0,shortage_step_mismatches=0,blockade_boundaries=0))
        self.assertEqual(row["first_examples"]["recoveries"]["month"],2)
        saves[2][24]=[[]]
        self.assertEqual(s.survey(run,saves)["counts"]["blockade_boundaries"],1)
        saves[2]=self.save(2,1.,.2,gdp=.01)
        self.assertEqual(s.survey(run,saves)["counts"]["shortage_step_mismatches"],1)
        self.assertEqual(s.survey(run,saves)["counts"]["gdp_stock_changes"],1)

    def test_short_reordered_or_changed_boundaries_fail(self):
        a,b=self.save(0,1.,0.),self.save(1,.9,0.)
        run=dict(start=1,mode="mixed",completed_maps=2,admitted=True)
        wrong_mode=deepcopy(b)
        wrong_mode[34]=2
        for saves in ([a],[b,a],[a,a,b],[a,wrong_mode]):
            with self.assertRaises(ValueError):
                s.survey(run,saves)

    def test_published_coverage_and_evidence_limits(self):
        report=Path(__file__).resolve().parents[1]/"research"/"transport-screen.json"
        data=json.loads(report.read_bytes())
        self.assertEqual((data["advances"],data["country_months"]),(133,1330))
        self.assertEqual(data["counts"],dict(below_capacity=26,increased_income_loss=23,recoveries=23,recovered_with_rising_loss=20,
                                           gdp_stock_changes=0,shortage_step_mismatches=0,blockade_boundaries=0))
        self.assertFalse(any(data[k] for k in ("itemized_payments","combat_path_observed",
                                              "blockade_lift_observed","clean_calibration")))
