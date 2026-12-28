"""Synthetic journals only. No game, loader or save files needed."""
import unittest

from tools.passage_trial import ROUTES, digest, journal, trace_times


def rows(skip=False):
    out = [f"0\tstart\t{'SkipOpening' if skip else 'Observe'}\t20510515\t{digest('input')}"]
    out.extend(f"5\tnotice\t{i}\t2\t1940\t1\tTrue\t{'omit' if skip else 'show'}\t{digest(str(i))}"
               for i in range(1,10))
    routes = {digest(key):year for key,year in zip(ROUTES, [1895,1914]+[1890]*7)}
    ids = ",".join(sorted(routes))
    states = ",".join(f"{k}/{v}/open/allowed" for k,v in sorted(routes.items()))
    out.extend(f"{i}\troutes\t2\t1940\t1\t{ids}\t{states}" for i in [1505,9505,17505])
    out.append("17600\tstop\t9\t" + ("9" if skip else "0"))
    return "\n".join(out)


class PassageTrialTests(unittest.TestCase):
    def test_same_labels(self):
        self.assertEqual(journal(rows(),digest("input"),False), journal(rows(True),digest("input"),True))

    def test_changed_journal(self):
        for old,new in [("20510515","999"),("1940","1890"),("Observe","SkipOpening"),("show","omit"),
                        (digest("8"),digest("9")),("open","closed"),("allowed","unknown"),("1895","1914"),
                        ("17505","14000"), ("stop","abort"),(digest("kiel_canal"),digest("new"))]:
            with self.subTest(field=old),self.assertRaises(ValueError):
                journal(rows().replace(old,new,1),digest("input"),False)
        with self.assertRaises(ValueError):
            journal(rows(),digest("another"),False)

    def test_trace_excludes_decision_from_passages(self):
        trace = [dict(label="B02",dispatch=1,sent=2,**{"from":4},seen=10),
                 dict(label="decision test",dispatch=24,sent=28,**{"from":30},seen=36)]
        info = dict(name="B02",prompts=1,choices=1,skipped=9,prompt_ms=14,
                    free_map_by_ms=35,passage_min_ms=0)
        self.assertEqual(trace_times(trace,info)["first_decision_by_ms"],9)
        trace[1]["label"] = "Kiel"
        with self.assertRaises(ValueError):
            trace_times(trace,info)

    def test_reject_unfinished_journal(self):
        with self.assertRaises(ValueError):
            journal(rows().rsplit("\n",1)[0],digest("input"),False)
