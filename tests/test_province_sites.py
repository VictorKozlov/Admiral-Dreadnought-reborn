"""ECO-18. Static method and field checks without executing game code."""
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import Mock

from tools import province_sites as sites


class ProvinceSites(TestCase):
    def test_different_government_enum_rejected(self):
        fake = Mock()
        fake.info = {"Player+GovernmentModifiers":Mock(fields=["value","navy","growth","other"])}
        with self.assertRaisesRegex(ValueError,"government"):
            sites._components(fake)

    def test_different_callback_rejected(self):
        fake = Mock()
        fake.token.return_value = 0
        fake.name.return_value = "<NextTurn>b__108_1"
        with self.assertRaisesRegex(ValueError,"callback"):
            sites._posting(fake)

    @skipUnless(os.environ.get("ADMIRAL_GAME"),"Optional pinned installation")
    def test_pinned_regional_sequence(self):
        result = sites.audit(Path(os.environ["ADMIRAL_GAME"]))
        self.assertEqual((result["calls"],result["branches"]),(30,13))
        self.assertEqual((result["stock_precision"],result["regional_accumulator"]),(32,64))
        self.assertEqual(result["order"],["date","province","battle","income","national"])
        self.assertFalse(result["stored_development"] or result["stored_placement"] or result["game_code_executed"])
        self.assertEqual(result["parameters"]["province_dev_randomness"],.1)
