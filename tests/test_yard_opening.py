from copy import deepcopy
import lz4.block
import unittest

from campaign import snapshot
from tests.test_transport_payment_input import encode
from tools import yard_opening


def world():
    data = [None]*35
    data[1] = 53
    data[13] = [[None]*92 for _ in range(2)]
    for row in data[13]:
        row[66], row[69], row[70] = 1, 100., False
    return data


class RepairOpeningTests(unittest.TestCase):
    def test_three_arms_change_only_the_selected_ship_fields(self):
        opening = world()
        raw = encode(opening)
        self.assertEqual(yard_opening._changed(raw, 1, "control"), raw)
        active = yard_opening._changed(raw, 1, "active")
        paused = yard_opening._changed(raw, 1, "paused")
        for arm, payload in (("active", active), ("paused", paused)):
            expected = deepcopy(opening)
            for field, value in zip((66,69,70), yard_opening.MARKS[arm], strict=True):
                expected[13][1][field] = value
            self.assertEqual(snapshot.unpack(payload), expected)
        def body(payload):
            return lz4.block.decompress(payload[11:],uncompressed_size=int.from_bytes(payload[7:11],"big"))
        self.assertEqual([(a,b) for a,b in zip(body(active),body(paused),strict=True) if a!=b],
                         [(0xc2,0xc3)])
        self.assertEqual(snapshot.unpack(raw), opening)

    def test_refuses_unsupported_opening_or_different_storage(self):
        data = world()
        for field, value in ((66,2), (69,0.), (70,True), (66,True)):
            other = deepcopy(data)
            other[13][0][field] = value
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                yard_opening._changed(encode(other), 0, "active")
        with self.assertRaises(ValueError):
            yard_opening._changed(encode(data,single=False), 0, "paused")
        with self.assertRaises(ValueError):
            yard_opening._changed(encode(data), -1, "active")
