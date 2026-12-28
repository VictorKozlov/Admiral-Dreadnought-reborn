"""Horizon and vessel-state checks using small generated ledgers."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from campaign import horizons as h
from campaign import horizon_report as report


def ledger(actions=None, milestones=(20,), capital=("Normal", "Normal"), followup=("Planned", "Planned")):
    actions = actions or {}
    rows, vessels = [], []
    for month in range(1, 121):
        action = actions.get(month, "")
        rows.append(dict(nation="a", month=month, cash=1., actions=action,
                         proposals_rejected=int(action.startswith("rejected ")),
                         delivered=sum(m <= month for m in milestones)))
    for i, month in enumerate(h.HORIZONS):
        for ship, states in (("capital", capital), ("followup", followup)):
            vessels.append(dict(month=month, nation="a", vessel=ship, next_status=states[i]))
    return dict(rows=rows, vessels=vessels)


def summarize(run):
    with patch.object(h.sweep, "NAMES", ["a"], create=True):
        return next(h.summarize(run))


def as_csv(run, pair=0):
    return {k: "" if v is None else str(v) for k,v in dict(pair=pair, **summarize(run)).items()}


def refused():
    return {m: "rejected followup cash" for m in (25,40,49)}


class HorizonTests(unittest.TestCase):
    def test_late_refusal_and_late_acceptance_do_not_leak_into_first_cutoff(self):
        rejection = summarize(ledger({61: "rejected followup cash"}))
        self.assertEqual((rejection["followup60"], rejection["followup120"]), ("never_ordered", "rejected"))
        late_start = summarize(ledger({60: "rejected followup crew", 85: "started followup"},
                                      followup=("Planned", "Building")))
        self.assertEqual((late_start["followup60"], late_start["followup120"]), ("rejected", "in_work"))
        self.assertEqual((late_start["accepted"], late_start["refusal_count"]), (85, 1))
        with self.assertRaisesRegex(ValueError, "order attempts"):
            report.validate_row(late_start)

    def test_retry_counts_and_exact_milestones(self):
        start = {25: "rejected followup capacity", 40: "started followup", 49: "inactive build followup"}
        run = ledger(start, (60,120), followup=("Commissioning","InSea"))
        run["rows"][0]["cash"] = -.01
        run["rows"][59]["cash"] = -.02
        run["rows"][60]["cash"] = -100
        r = as_csv(run)
        report.validate_row(r)
        self.assertEqual((r["accepted"],r["refusal_count"],r["last_refusal"]), ("40","1","capacity"))
        self.assertEqual((r["negative60"],r["negative120"]), ("1","2"))
        self.assertEqual((r["first"],r["second"]), ("60","120"))
        metrics = report.metrics([r])
        self.assertEqual(metrics["accepted_after_retry"], 1)
        self.assertEqual(metrics["final_refusal_capacity"], 0)
        self.assertEqual(metrics["second_right_censored_60"], 1)
        self.assertIsNone(metrics["second_median_if_observed_60"])
        self.assertEqual(metrics["second_median_if_observed_120"], 120)
        self.assertEqual(metrics["finished_later"], 1)

    def test_unobserved_milestones_depend_on_available_orders(self):
        first_pending = as_csv(ledger(refused(), (85,), capital=("Building","Normal")))
        both_pending = as_csv(ledger({25:"started followup"}, (90,90),
                                     capital=("Building","Normal"), followup=("Building","Normal")), 1)
        rejected = as_csv(ledger(refused()), 2)
        for r in (first_pending, both_pending, rejected):
            report.validate_row(r)
        values = report.metrics([first_pending, both_pending, rejected])
        self.assertEqual(values["first_right_censored_60"], 2)
        self.assertEqual(values["second_right_censored_60"], 1)
        self.assertEqual(values["second_no_remaining_order_60"], 2)
        self.assertEqual(values["second_unobserved_60"], 3)
        self.assertEqual(values["final_refusal_cash"], 2)
        self.assertEqual(values["second_median_if_observed_120"], 90)
        self.assertEqual(values["second_unobserved_120"], 2)
        self.assertEqual(values["second_right_censored_120"], 0)

    def test_delivery_order_is_chronological_not_hull_order(self):
        r = as_csv(ledger({25:"started followup"}, (40,85), capital=("Building","Normal"),
                          followup=("Normal","Normal")))
        report.validate_row(r)
        self.assertEqual((r["first"], r["second"]), ("40","85"))
        values = report.metrics([r])
        self.assertEqual(values["capital_in_work_60"], 1)
        self.assertEqual(values["followup_complete_60"], 1)
        self.assertEqual(values["second_right_censored_60"], 1)

    def test_commission_survives_later_loss_or_scrapping(self):
        for status, expected in (("Sunk","lost"), ("Scrapped","cancelled"), ("Mothballed","unavailable"),
                                 ("Repairing","unavailable"), ("Refit","unavailable")):
            with self.subTest(status=status):
                r = as_csv(ledger({25:"started followup"}, (20,48), followup=("Normal",status)))
                self.assertEqual(r["followup120"], expected)
                self.assertEqual((r["second"], r["delivered60"], r["delivered120"]), ("48","2","2"))
                with self.assertRaisesRegex(ValueError, "Outside EXP-13 scope"):
                    report.validate_row(r)

    def test_unfinished_job_lost_or_cancelled_without_commission(self):
        for status, expected in (("Sunk","lost"), ("Scrapped","cancelled"), ("Planned","cancelled")):
            with self.subTest(status=status):
                r = summarize(ledger({25:"started followup"}, followup=("Building",status)))
                self.assertEqual((r["followup60"],r["followup120"]), ("in_work",expected))
                self.assertIsNone(r["second"])
                self.assertEqual(r["delivered120"], 1)

    def test_invalid_ledgers_are_rejected(self):
        for field, value in (("delivered",0), ("delivered",3), ("cash",float("nan")),
                             ("month",59), ("proposals_rejected",1)):
            run = ledger()
            run["rows"][59][field] = value
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                summarize(run)
        for run in (ledger({25:"started followup",40:"started followup"}),
                    ledger(milestones=()), ledger({25:"rejected followup invented"})):
            with self.assertRaises(ValueError):
                summarize(run)
        short = ledger()
        short["rows"].pop()
        with self.assertRaises(ValueError):
            summarize(short)

    def test_invalid_report_values_never_create_fake_censoring(self):
        row = as_csv(ledger(refused()))
        for changes in ({"negative60":"61","negative120":"61"}, {"negative120":"61"},
                        {"negative60":"-1"}, {"first":"121"}, {"second":"121"}, {"first":""},
                        {"accepted":"0"}, {"last_refusal":"unknown"}, {"refusal_count":"2"},
                        {"delivered120":"2"}, {"first":"77","second":"52"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                report.validate_row(dict(row, **changes))

    def test_one_bad_month_in_long_prefix_stops_comparison(self):
        short = dict(reason="horizon", rows=list(range(60)), trace=[0], vessels=[1])
        for name in ("rows", "trace", "vessels"):
            long = dict(deepcopy(short), rows=list(range(120)))
            long[name][0] = -1
            with (self.subTest(name=name), patch.object(h.sweep,"NAMES",["a"],create=True),
                  patch.object(h.sweep,"PARAM",None,create=True), patch.object(h.sweep,"TABLES",None,create=True),
                  patch.object(h.config,"resolve"), patch.object(h.engine,"run",side_effect=[short,long]),
                  self.assertRaisesRegex(ValueError,"First 60 months differ")):
                h.compare({})


if __name__ == "__main__":
    unittest.main()
