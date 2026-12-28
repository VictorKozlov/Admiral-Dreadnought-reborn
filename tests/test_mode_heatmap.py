from unittest import TestCase
from xml.etree import ElementTree as xml
from tools import mode_heatmap as mh


def cases():
    turns,windows = [],[]
    for j,m in enumerate(mh.MODES):
        base = dict(start=str(j+1),mode=m)
        last = 20 if j%2 else 30
        turns.extend(dict(base,month=str(k),wall_ms="3000") for k in range(1,last+1))
        for key,(_,end) in mh.WINDOWS.items():
            windows.append(dict(base,window=key,captured=str(int(end<=last)),wall_ms="3000" if end<=last else ""))
    return turns,windows


class Heatmap(TestCase):
    def test_exposes_unobserved_and_actual(self):
        svg = xml.fromstring(mh.draw(*cases()))
        labels = [n.text for n in svg.iter() if n.tag.endswith("title")]
        self.assertEqual(len(labels),181)
        self.assertEqual(sum(v.endswith("Unobserved") for v in labels),30)

    def test_bad_month_mode_or_median(self):
        for action in ("duplicate","missing","mode","median","nonpositive"):
            t,w = cases()
            if action=="duplicate": t.append(t[0])
            if action=="missing": del t[1]
            if action=="mode": t[0]["mode"]="fast"
            if action=="median": w[1]["wall_ms"]="2999"
            if action=="nonpositive": t[0]["wall_ms"]="0"
            with self.assertRaises(ValueError):
                mh.draw(t,w)
