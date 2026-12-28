import os
import unittest
from unittest.mock import patch
from tools import fresh_expiry as fe


class Expiry(unittest.TestCase):
    def test_index_includes_equality_and_position_matters(self):
        self.assertEqual([fe.sweep_flags(x) for x in (-1,0,1)],
                         [[False,False],[True,False],[True,True]])
        self.assertEqual(fe.sweep_flags(1,current=1),[True,False])
        for bad in (True,None,0.,2**31):
            with self.assertRaises(ValueError):
                fe.sweep_flags(bad)
        with self.assertRaises(ValueError):
            fe.sweep_flags(0,current=-1)

    def test_single_credit_can_tolerate_only_a_small_change(self):
        result = fe.january_limit()
        self.assertEqual(result["single_credits"],[18313998,18314000,18314002])
        self.assertEqual(result["no_change_compatible"],[18314002])
        self.assertEqual(result["possible_credit_reductions"],list(range(0,75,2)))
        self.assertTrue(result["actual_expiry_unknown"])
        self.assertTrue(result["extra_writes_assumed_absent"])

    def test_overlap(self):
        for address,width in ((304,0),(304,4),(301,4),(307,1),(296,16)):
            self.assertTrue(fe._overlap(address,width))
        for address,width in ((300,4),(308,1),(288,16)):
            self.assertFalse(fe._overlap(address,width))

    @unittest.skipUnless(os.environ.get("ADMIRAL_GAME"),"Read-only installed check")
    def test_installed_routes_and_changed_field(self):
        game = os.environ["ADMIRAL_GAME"]
        result = fe.verify(game)
        self.assertEqual(result["matching_store_offsets"],2)
        self.assertEqual(result["stored_property"],"hullPartSizeZ")
        self.assertFalse(result["verified_fresh_allocation"])
        self.assertIsNone(result["observed_expiry"])
        self.assertEqual(result["observed_payments"],0)
        s = fe.design_sites._Sites(game)
        with patch.dict(fe.SIZES,{"Ship.Init":95}):
            with self.assertRaisesRegex(ValueError,"Changed method interval"):
                fe._accesses(s)
