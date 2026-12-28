from copy import deepcopy
from unittest import TestCase

from campaign.config import read
from campaign.ship_evidence import REFERENCE, reduce_frame, verify_public


def hull(key,status):
    row = [None]*92
    row[1],row[10],row[15:18] = key,b"test",[120.,1.,2.]
    row[41],row[62],row[66],row[67],row[68] = 2,b"italy",status,60,False
    row[69],row[85] = 100,0 if status==2 else 1
    return row


class ShipMatchTests(TestCase):
    def setUp(self):
        self.world = [None]*35
        self.world[13] = [hull(b"a",2),hull(b"b",1),hull(b"c",0)]
        self.world[14] = []
        self.terms = {b"test":(.5,.7)}

    def test_identity_order_and_aggregate_privacy(self):
        anchor,fixed,state = reduce_frame(self.world,None,self.terms)
        self.assertEqual(fixed["other_normal"],1)
        self.assertEqual(fixed["excluded_designs"],1)
        self.assertEqual(state["status"],2)
        self.assertFalse(any(type(v) is bytes for v in [*fixed.values(),*state.values()]))
        later = deepcopy(self.world)
        later[13][0][66] = 11
        later[13].reverse()
        a, details, current = reduce_frame(later,anchor[0],self.terms)
        self.assertEqual((anchor,fixed),(a,details))
        self.assertEqual(current["status"],11)

    def test_numeric_status_rejects_boolean_or_non_finite(self):
        for index in (67,69,85):
            for value in (False,True,float("nan"),float("inf"),-1,101):
                other = deepcopy(self.world)
                other[13][0][index] = value
                with self.subTest(slot=index,value=value),self.assertRaises(ValueError):
                    reduce_frame(other,None,self.terms)

    def test_whole_document_and_linked_data_are_verified(self):
        doc = read(REFERENCE)
        reduced = deepcopy(doc["matched"])
        verify_public(doc,reduced)
        with self.assertRaises(ValueError):
            verify_public(doc,{**reduced,"role":1})
        doc["january_quote"]["class_price"] += 1
        with self.assertRaises(ValueError):
            verify_public(doc,reduced)

    def test_ambiguous_keys_unrelated_work_and_role_changes(self):
        for i,j,v in [(0,1,b"b"),(1,66,2),(0,41,1),(0,68,0),(0,10,b"unseen"),(0,62,b"elsewhere")]:
            other = deepcopy(self.world)
            other[13][i][j] = v
            with self.subTest(slot=j),self.assertRaises(ValueError):
                reduce_frame(other,None,self.terms)
        with self.assertRaises(ValueError):
            reduce_frame(self.world,b"missing",self.terms)
