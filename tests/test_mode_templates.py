import csv
from pathlib import Path
import unittest
from unittest.mock import patch
from tools import mode_templates as mt


def ship(key, state=0, ref=None, owner=b"japan", form=b"bb"):
    row = [None]*92
    row[1:4] = key,ref,form
    row[62],row[66] = owner,state
    return row


def save(*ships, month=1):
    data = [None]*35
    data[1],data[3],data[5],data[13],data[34] = 53,1890,[month],list(ships),1
    return data


def take(*ships):
    return mt.inventory(save(*ships),1,"mixed")


class Inventory(unittest.TestCase):
    def test_owner_type_and_state_required_for_each_link(self):
        before = take(ship(b"older"),ship(b"old",owner=b"italy"),ship(b"a",1),ship(b"c",1))
        after = take(ship(b"a",2,b"new"),ship(b"b",2,b"new"),ship(b"c",10,b"new"),
                     ship(b"d",2,b"new",owner=b"usa"),ship(b"e",10,b"new",form=b"ca"),
                     ship(b"f",1,b"new"),ship(b"g",7,b"new"),ship(b"new"),ship(b"other",form=b"ca"))
        delta = mt.transition(before,after,{b"older",b"old",b"other"})
        self.assertEqual((delta["added"],delta["removed"],delta["reappeared"]),(2,2,1))
        self.assertEqual((delta["added_nations"],delta["absent_owner_class"]),(1,1))
        self.assertEqual((delta["linked_build_designs"],delta["linked_build_hulls"]),(1,2))
        self.assertEqual((delta["linked_refit_designs"],delta["linked_refit_hulls"]),(1,1))
        self.assertEqual((delta["new_build_hulls"],delta["existing_refit_hulls"]),(1,1))
        self.assertEqual(delta["build_nations"],"japan")
        self.assertNotIn("b'new'",str(delta))

    def test_bad_identifiers_shapes_classes_and_duplicate_entries(self):
        for group in ([ship(b"")],[ship(b"bad",99)],[ship(b"a"),ship(b"a",2)],
                      [ship(b"a",owner=b"unknown")],[ship(b"a",form=b"bad")],[[None]*91]):
            with self.assertRaises(ValueError):
                take(*group)

    def test_existing_identity_cannot_switch_owner_or_class(self):
        for row in (ship(b"x",owner=b"usa"),ship(b"x",form=b"ca")):
            with self.assertRaises(ValueError):
                mt.transition(take(ship(b"x")),take(row),{b"x"})

    def test_rejects_wrong_campaign_or_month(self):
        for month,mode in ((2,"mixed"),(1,"fast"),(1,"bad")):
            with self.assertRaises(ValueError):
                mt.inventory(save(),month,mode)

    def test_keeps_setup_and_interruption_outside_successive_headers(self):
        run = dict(start=1,mode="mixed",completed_maps=3,admitted=True,
                   loader={"covered":True},stop_seen=True,dispatched=True)
        files = {f"m{m:02d}.bin":save(month=m) for m in range(4)}
        blocks = [dict(prior_failure_lines=v,phases_ms=[("ManageFleet",10)]) for v in (2,3,4)]
        counters = dict(ai=dict(design={"increases":0},generator={"simple_refit_flag":0}))
        calls = []
        def reader(name):
            calls.append(name)
            return files.get(name,b"{}")
        with patch.object(mt.ms,"_timers",return_value=(blocks,{"failure_lines":10})), \
             patch.object(mt.ms,"_ui"),patch.object(mt.mi,"counters",return_value=counters), \
             patch.object(mt.snapshot,"unpack",side_effect=lambda x:x):
            first,second = mt.series(run,files,reader)
            self.assertEqual((first["setup_through_first"],first["warning_lines"],first["after_last"]),(2,None,None))
            self.assertEqual((second["setup_through_first"],second["warning_lines"],second["after_last"]),(None,3,5))
            self.assertNotIn("m03.bin",calls)
            for key in ("admitted","dispatched","stop_seen"):
                with self.assertRaises(ValueError):
                    mt.series(dict(run,**{key:False}),files,reader)
            del files["m01.bin"]
            with self.assertRaises(ValueError):
                mt.series(run,files,reader)


def published(name):
    source = Path(__file__).resolve().parents[1]/"research"/("mode-"+name+".csv")
    with source.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


class Publication(unittest.TestCase):
    def test_each_completed_turn_matches_and_balances(self):
        previous = {}
        turns,rows = published("turns"),published("templates")
        self.assertEqual(len(rows),133)
        for row,turn in zip(rows,turns,strict=True):
            for a,b in (("start","start"),("month","month"),("mode","mode"),("manage_ms","ManageFleet_ms"),
                        ("increases","ai_design_increases"),("simple_refits","ai_simple_refit")):
                self.assertEqual(row[a],turn[b])
            start = row["start"]
            self.assertEqual(int(row["before"]),previous.get(start,80))
            self.assertEqual(int(row["after"]),int(row["before"])+int(row["added"])-int(row["removed"]))
            previous[start] = int(row["after"])
            owners = row["nations"].split("|") if row["nations"] else []
            self.assertEqual(len(set(owners)),int(row["added_nations"]))
            self.assertTrue(set(owners)<=mt.ms.MAJORS-{"germany"})
            self.assertLessEqual(len(owners),int(row["added"]))
            if row["build_nations"]:
                self.assertTrue(set(row["build_nations"].split("|"))<=set(owners))
            self.assertEqual(int(row["new_build_hulls"]),int(row["linked_build_hulls"]))
            self.assertEqual(int(row["existing_refit_hulls"]),int(row["linked_refit_hulls"]))

    def test_boundaries_do_not_lose_or_duplicate_warnings(self):
        rows = published("templates")
        for campaign in published("windows"):
            if campaign["window"]!="setup":
                continue
            data = [r for r in rows if r["start"]==campaign["start"]]
            self.assertEqual([r for r in data if r["setup_through_first"]],[data[0]])
            self.assertEqual([r for r in data if r["after_last"]],[data[-1]])
            self.assertEqual([r for r in data if r["warning_lines"]],data[1:])
            self.assertEqual(sum(int(r[k] or 0) for r in data for k in
                                 ("warning_lines","setup_through_first","after_last")),int(campaign["run_failure_lines"]))

    def test_published_examples_and_slow_turns(self):
        rows = published("templates")
        by_turn = {(int(r["start"]),int(r["month"])):r for r in rows}
        peak = by_turn[1,28]
        self.assertEqual([int(peak[k]) for k in ("before","after","added_nations","absent_owner_class",
                                                 "linked_build_designs","linked_build_hulls")],[29,36,7,6,2,6])
        self.assertEqual(peak["build_nations"],"france|usa")
        self.assertEqual(by_turn[5,18]["added"],"0")
        self.assertEqual(by_turn[3,21]["added"],"20")
        slow = [r for r,t in zip(rows,published("turns"),strict=True) if int(t["wall_ms"])>=10000]
        self.assertEqual([len(slow),sum(r["warning_lines"]=="0" for r in slow),
                          sum(int(r["linked_build_hulls"]) for r in slow)],[12,5,15])
        for mode,added,gone in (("mixed",12,53),("fast",42,43)):
            common = [r for r in rows if r["mode"]==mode and 16<=int(r["month"])<=19]
            self.assertEqual(tuple(sum(int(r[k]) for r in common) for k in ("added","removed")),(added,gone))
