"""PERF-04. Exercise the detached reducer using synthetic counters and sealed public shapes."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from itertools import permutations
import json
from statistics import median, quantiles
from unittest import TestCase, main
from unittest.mock import patch

from tools import trace_control as trace


def receipt():
    shapes = []
    for k,(name,calls,turns) in enumerate((("quiet",198,1324),("pressure",404,649))):
        rows = []
        for i in range(60):
            # Control costs drift with sample index. The incremental callback
            # time changes sign and CPU quantizes in 15.625 ms steps.
            base = 100+i
            rows.append(dict(order=(i+3*k)%6,off=[base*turns,0,0,0,0,0],
                             ledger=[(base+15)*turns,156250,0,0,0,0],
                             callbacks=[(base+i-30)*turns,156250,0,0,0,0]))
        shapes.append(dict(shape=name,calls=calls,turns=turns,samples=rows))
    return dict(schema=1,split="managed-trace-control",source=trace.SHAPE_DIGEST,
                frequency=10_000_000,warmups=12,triples=60,target=262144,
                eligible_for_timing=False,shapes=shapes)


class TraceControl(TestCase):
    def test_pinned_shapes(self):
        source = trace.SHAPES.read_bytes().replace(b"\r\n",b"\n")
        result = trace.projection(source)
        self.assertEqual(result,trace.projection(source.replace(b"\n",b"\r\n")))
        quiet,pressure = result
        self.assertEqual(quiet["depth_counts"],[111,52,35])
        self.assertEqual(pressure["depth_counts"],[283,91,30])
        self.assertNotIn("GenerateShip",quiet["kinds"])
        self.assertEqual(pressure["kinds"]["GenerateShip"],139)
        self.assertEqual(pressure["kinds"]["Refit"],42)
        self.assertEqual([row["edges"] for row in result],[396,808])
        for altered in (source[1:],source+b"\n",source.replace(b"Refit",b"Other",1),
                        source.replace(b"\t0\t",b"\t1\t",1)):
            with self.assertRaises(ValueError):
                trace.projection(altered)

    def test_redaction_and_preorder(self):
        def scope(i,parent,kind="Cache",name="-"):
            return dict(id=i,parent=parent,kind=kind,state=-1,next=-1,flags=0,
                        attempt=-1,limit=-1,result=-1,nation=name,start=76543)
        rows = [scope(1,0),scope(2,1,"Advance","private"),scope(3,1),scope(4,0)]
        lines = trace.anonymous("quiet",rows)
        self.assertEqual([int(s.split("\t")[2]) for s in lines],[0,1,1,0])
        self.assertNotIn("private","".join(lines))
        self.assertNotIn("76543","".join(lines))
        for change in (dict(parent=2),dict(kind="unrecognized"),dict(flags=99),dict(flags=False),
                       dict(result=0),dict(nation="unexpected")):
            with self.assertRaises(ValueError):
                trace.anonymous("quiet",rows[:-1]+[dict(rows[-1],**change)])

    def test_counter_units_and_signs(self):
        raw = receipt()
        sample = raw["shapes"][0]["samples"][2]
        sample["ledger"][2:] = [128,2,1,0]
        study = trace.assemble(raw)
        self.assertFalse(study["eligible_for_timing"])
        self.assertIsNone(study["game_overhead_ms"])
        self.assertIsNone(study["stock_overhead_ms"])
        self.assertIsNone(study["matched_game_outcomes"])
        self.assertEqual(study["orders"],list(map(list,permutations(("off","ledger","callbacks")))))
        self.assertEqual(study["pairs_per_order"],10)
        quiet,pressure = study["summary"]
        self.assertEqual(quiet["timed_scopes_per_arm"],60*262152)
        self.assertEqual(pressure["timed_scopes_per_arm"],60*262196)
        self.assertEqual(quiet["observed_cpu_counter_gcd_100ns"],156250)
        ledger = quiet["arms"]["ledger"]
        self.assertEqual(ledger["allocated_bytes"],128)
        self.assertEqual(ledger["batches_with_allocations"],1)
        self.assertEqual(ledger["gc_collections"],[2,1,0])
        self.assertEqual(ledger["batches_with_gc"],1)
        series = quiet["contrasts"]["callbacks_minus_off"]
        self.assertEqual((series["positive_pairs"],series["zero_pairs"],series["negative_pairs"]),(29,1,30))
        self.assertAlmostEqual(series["wall_us_per_turn"]["median"],-.05)
        self.assertAlmostEqual(series["wall_us_per_turn"]["p05"],-2.705)
        self.assertAlmostEqual(series["wall_us_per_turn"]["p95"],2.605)
        self.assertAlmostEqual(series["median_ns_per_scope"],-50/198)
        self.assertAlmostEqual(series["cpu_us_per_turn"]["median"],15625/1324)
        self.assertAlmostEqual(series["order_median_span_us"],.5)
        self.assertAlmostEqual(series["second_minus_first_half_median_us"],3)
        self.assertAlmostEqual(pressure["contrasts"]["callbacks_minus_ledger"]["wall_us_per_turn"]["median"],-1.55)

    def test_paired_differences_precede_quantiles(self):
        raw = receipt()
        for i,row in enumerate(raw["shapes"][0]["samples"]):
            row["off"][0] = (1,12,10)[i%3]*13240
            row["callbacks"][0] = (7,15,1)[i%3]*13240
        quiet = trace.assemble(raw)["summary"][0]
        self.assertAlmostEqual(quiet["arms"]["callbacks"]["wall_us_per_turn"]["median"],7)
        self.assertAlmostEqual(quiet["arms"]["off"]["wall_us_per_turn"]["median"],10)
        self.assertAlmostEqual(quiet["contrasts"]["callbacks_minus_off"]["wall_us_per_turn"]["median"],3)

    def test_malformed_receipts(self):
        cases = (
            lambda r,t,s:r.update(schema=True), lambda r,t,s:r.update(source="changed"),
            lambda r,t,s:r.update(frequency=0), lambda r,t,s:r.update(frequency=1e7),
            lambda r,t,s:r.update(eligible_for_timing=0), lambda r,t,s:r.update(eligible_for_timing=True),
            lambda r,t,s:r.update(warmups=6), lambda r,t,s:r.update(triples=59),
            lambda r,t,s:r.update(target=1), lambda r,t,s:r.update(split="stock"),
            lambda r,t,s:r["shapes"].reverse(),lambda r,t,s:r["shapes"].pop(),
            lambda r,t,s:t.update(shape="pressure"),lambda r,t,s:t.update(turns=1),
            lambda r,t,s:t.update(calls=199), lambda r,t,s:t["samples"].pop(),
            lambda r,t,s:t["samples"].reverse(),lambda r,t,s:s.update(order=False),
            lambda r,t,s:s.update(order=3),lambda r,t,s:s.update(secret="sensitive"),
            lambda r,t,s:s["off"].pop(),lambda r,t,s:s.pop("callbacks"),
            lambda r,t,s:s["off"].__setitem__(0,0),lambda r,t,s:s["ledger"].__setitem__(1,-1),
            lambda r,t,s:s["ledger"].__setitem__(2,False),lambda r,t,s:s["callbacks"].__setitem__(3,2**63),
            lambda r,t,s:s["callbacks"].__setitem__(4,float("nan")))
        for i,change in enumerate(cases):
            with self.subTest(case=i):
                raw = receipt()
                trial = raw["shapes"][0]
                change(raw,trial,trial["samples"][0])
                with self.assertRaises(ValueError):
                    trace.assemble(raw)

    def test_reduction_integrity(self):
        example = trace.report()
        with patch.object(trace,"read",return_value=example):
            example["summary"][0]["turns_per_batch"] -= 1
            with patch.object(trace,"PUBLIC_DIGEST",trace.digest(example)),self.assertRaises(ValueError):
                trace.report()

    def test_publication_pins_the_original_raw_receipt(self):
        publication = trace.report()
        raw = publication["raw"]
        # Reorder keys without changing the canonical JSON digest. The original
        # native receipt serializes in a fixed order and must still match.
        raw["frequency"] = raw.pop("frequency")
        self.assertEqual(trace.digest(publication),trace.PUBLIC_DIGEST)
        with patch.object(trace,"read",return_value=publication),self.assertRaises(ValueError):
            trace.report()

    def test_frozen_pairs_independent_quantiles(self):
        publication = trace.report()
        self.assertFalse(publication["eligible_for_timing"])
        self.assertIsNone(publication["stock_overhead_ms"])
        self.assertIsNone(publication["game_overhead_ms"])
        self.assertEqual(publication["raw"]["frequency"],10_000_000)
        medians = []
        for study,summary in zip(publication["raw"]["shapes"],publication["summary"]):
            samples = study["samples"]
            self.assertEqual([sum(r["order"]==i for r in samples) for i in range(6)],[10]*6)
            for r in samples:
                for arm in ("off","ledger","callbacks"):
                    self.assertEqual(r[arm][2:],[0,0,0,0])
            self.assertEqual(summary["observed_cpu_counter_gcd_100ns"],156250)
            for a,b in (("callbacks","off"),("ledger","off"),("callbacks","ledger")):
                differences = [(r[a][0]-r[b][0])/(10*study["turns"]) for r in samples]
                quant = quantiles(differences,n=20,method="inclusive")
                contrast = summary["contrasts"][a+"_minus_"+b]
                result = contrast["wall_us_per_turn"]
                self.assertAlmostEqual(result["median"],median(differences))
                self.assertAlmostEqual(result["p05"],quant[0])
                self.assertAlmostEqual(result["p95"],quant[-1])
                self.assertAlmostEqual(contrast["second_minus_first_half_median_us"],
                                       median(differences[30:])-median(differences[:30]))
                medians.append(round(result["median"],3))
        self.assertEqual(medians,[65.421,63.230,2.102,133.548,127.472,5.832])
        self.assertEqual(publication["summary"][0]["contrasts"]["callbacks_minus_ledger"]["negative_pairs"],1)
        self.assertEqual(publication["summary"][1]["contrasts"]["callbacks_minus_ledger"]["negative_pairs"],0)

    def test_cli_rejects_without_revealing_paths(self):
        with patch("sys.argv",["trace_control","--check-shapes"]),redirect_stdout(StringIO()) as out:
            trace.main()
            self.assertEqual(json.loads(out.getvalue())["split"],"projection-only")
        with patch("sys.argv",["trace_control","--receipt","sensitive/receipt.json"]), \
             redirect_stderr(StringIO()) as err,redirect_stdout(StringIO()) as out:
            with self.assertRaises(SystemExit):
                trace.main()
            self.assertEqual(out.getvalue(),"")
            self.assertNotIn("sensitive",err.getvalue())

    def test_cli_receipt_is_structurally_checked(self):
        with patch("sys.argv",["trace_control","--receipt","sample.json"]), \
             patch.object(trace.verify,"checked_file",return_value=trace.SHAPES), \
             patch.object(trace,"read",return_value=receipt()),redirect_stdout(StringIO()) as out:
            trace.main()
            self.assertEqual(json.loads(out.getvalue()),trace.assemble(receipt()))


if __name__=="__main__":
    main()
