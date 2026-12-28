"""ECO-16. Control-flow guards and admission checks, without launching the game."""
from contextlib import redirect_stderr
from io import StringIO
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from tools import growth_sites as sites


class GrowthSites(TestCase):
    def test_clobbered_or_misaligned_year_rejected(self):
        s = Mock()
        def instruction(*writes,size=2):
            return SimpleNamespace(regs_access=lambda:((),writes),reg_name=lambda key:key,size=size)
        reg = {"rsi","esi","si","sil"}
        s.at.side_effect = [instruction("eax"),instruction("edx")]
        sites._unmodified(s,"method",27,31,reg)
        for alias in reg:
            s.at.side_effect = [instruction("eax"),instruction(alias)]
            with self.assertRaisesRegex(ValueError,"Overwritten"):
                sites._unmodified(s,"method",27,31,reg)
        s.at.side_effect = [instruction(size=5)]
        with self.assertRaisesRegex(ValueError,"boundary"):
            sites._unmodified(s,"method",27,31,reg)

    def test_partial_private_inputs_never_opened(self):
        with patch("sys.argv",["growth","--game","unused","--folder","missing"]),redirect_stderr(StringIO()):
            with patch.object(sites,"audit") as image,self.assertRaises(SystemExit):
                sites.main()
            image.assert_not_called()

    def test_mismatched_or_unsupported_seat_rejected(self):
        from campaign import snapshot, conscription
        p = [None]*60
        p[14:17] = [0,.002,1.2]
        p[18:20] = [.0037,505.]
        p[27:30] = [0.,0.,0.]
        p[31],p[49],p[50],p[52] = 1.,False,False,0.
        z = list(p)
        z[15],z[52] = .004,1e6
        o = dict(wealth=0,raw_growth=.002,loss_income=0,loss_gdp=0,capacity=1,national_stock=0,
                 growth_multiplier=1.2,growth_gov=.95)
        saved = dict(growth_multiplier=1.2,cycle_offset=505.)
        a,b = ({6:r,9:[],24:[]} for r in (p,z))
        def seat():
            return sites._seat(o,a,b,"italy",saved,None)
        with patch.object(snapshot,"index",side_effect=lambda rows,*_:{"italy":rows}), \
             patch.object(snapshot,"politics",return_value={"growth_gov":.95}), \
             patch.object(conscription,"diplomacy",return_value={"war_relations":0}):
            self.assertEqual(seat(),(.004,1e6,.0037))
            for field in (14,15,16,19,27,28,29,31,49,50,52):
                old = p[field]
                p[field] = old+1
                with self.assertRaises(ValueError):
                    seat()
                p[field] = old
            b[24] = ["blockade"]
            with self.assertRaises(ValueError):
                seat()

    @skipUnless(os.environ.get("ADMIRAL_GAME"),"Optional pinned installation")
    def test_verified_arguments_parameters_and_movement(self):
        result = sites.audit(Path(os.environ["ADMIRAL_GAME"]))
        self.assertFalse(result["game_code_executed"])
        self.assertEqual((result["calls"],result["branches"]),(28,17))
        self.assertEqual(result["initial_growth_year"],"startYear")
        self.assertEqual(result["subsequent_growth_argument"],0)
        self.assertEqual(result["subsequent_growth_slot"],0)
        self.assertEqual(result["parameters"]["change_limit_wealth_growth"],1)
