import unittest
from tools import mode_bounds as b


class IdealBounds(unittest.TestCase):
    def test_worst_turn_can_change_and_remaining_time_stays(self):
        a = dict(start=1,month=1,wall_ms=12000,timer_ms=11000,ManageFleet_ms=10000,RefitShips_ms=1000)
        c = dict(a,month=2,wall_ms=10000,timer_ms=9900,ManageFleet_ms=1000,RefitShips_ms=8000)
        result = b.analyze([a,c])
        group = result["slow"]["ManageFleet_ms"]
        self.assertEqual(group[1]["maximum_ms"],9500)
        self.assertEqual(group[1]["total_ms"],16500)
        self.assertEqual(group[-1]["total_ms"],11000)
        self.assertEqual(group[1]["ten_seconds_or_more"],0)
        self.assertIsNone(result["measured_speedup"])
        for bad in ([a,a],[dict(a,timer_ms=10999)],[dict(c,wall_ms=9899)],[]):
            with self.assertRaises(ValueError):
                b.analyze(bad)

    def test_registered_slices_and_phase_limits(self):
        data = b.study()
        self.assertEqual([data[k]["turns"] for k in ("all_turns","early","slow")],[133,90,12])
        self.assertEqual(data["all_turns"]["wall_ms"],665177)
        self.assertEqual(data["slow"]["ManageFleet_ms"][-1]["saved_ms"],230740)
        self.assertEqual(data["slow"]["RefitShips_ms"][-1]["saved_ms"],6741)
        for label in ("all_turns","early","slow"):
            sample = data[label]
            for name in b.PHASES:
                saved = [v["saved_ms"] for v in sample[name]]
                self.assertEqual(saved,sorted(saved))
                self.assertEqual(saved[0],0)
                self.assertEqual(saved[2],saved[-1]*.75)
