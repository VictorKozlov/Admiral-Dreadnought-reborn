from copy import deepcopy
import unittest

from campaign import snapshot
from tools import finance_witness, transport_payment_input as control, verify_study
from tests.test_expense_operands import receipt
from tests.test_invoice_observation import bits


def world():
    d=[None]*35
    d[1]=53
    d[3]=1940
    d[5]=[0]
    d[6]=[]
    d[18]=d[24]=[]
    d[25:28]=[False,False,0]
    d[34]=1
    for country in ("germany","britain","france","spain"):
        p=[None]*60
        p[1]=country.encode("ascii")
        p[2]=country=="germany"
        p[4]=True
        p[27]=0.
        p[31]=1.25
        d[6].append(p)
    return d


def encode(data,*,single=True):
    import lz4.block
    import msgpack
    body=msgpack.packb(data,use_single_float=single)
    packed=lz4.block.compress(body,store_size=False)
    return b"\xc9"+(len(packed)+5).to_bytes(4,"big")+b"\x63\xd2"+len(body).to_bytes(4,"big")+packed


class ShortageInput(unittest.TestCase):
    def test_only_the_registered_fields_can_change(self):
        original=world()
        raw=encode(original)
        edited=snapshot.unpack(control.derive(raw))
        for p in original[6]:
            country=p[1].decode("ascii")
            if country in control.TARGETS:
                p[27]=control.LOSS
                p[31]=control.TARGETS[country]
        self.assertEqual(edited,original)
        self.assertEqual(raw,encode(world()))
        self.assertEqual(control.derive(raw),control.derive(raw))

    def test_wrong_world_prior_shortage_and_double_precision_fail(self):
        bad=world()
        bad[6][0][31]=.98
        with self.assertRaises(ValueError):
            control.derive(encode(bad))
        bad=world()
        bad[5]=[1]
        with self.assertRaises(ValueError):
            control.derive(encode(bad))
        with self.assertRaises(ValueError):
            control.derive(encode(world(),single=False))

    def test_only_registered_arm_uses_the_shortage_receipt(self):
        pin="1"*64
        body=f"|notice|manual|1940|0|1|{pin}"
        self.assertEqual(verify_study.operand_request("Q007"+body+"|expense-shortage","Q007",pin),
                         ("notice",1))
        pilot=body.replace("|manual|","|pilot|")
        self.assertEqual(verify_study.operand_request("Q008"+pilot+"|expense-shortage","Q008",pin),
                         ("notice",1))
        for key,command in (("Q007",pilot),("Q008",body),("Q008",pilot.replace("|0|1|","|0|2|"))):
            with self.assertRaises(ValueError):
                verify_study.operand_request(key+command+"|expense-shortage",key,pin)
        with self.assertRaises(ValueError):
            verify_study.request("Q008"+pilot,"Q008",pin)
        for key,arm in (("Q005","expense-shortage"),("Q007","expense-operands"),("Q006","expense-shortage")):
            with self.assertRaises(ValueError):
                verify_study.operand_request(key+body+"|"+arm,key,pin)


class AfterPayment(unittest.TestCase):
    def test_actual_field_and_price_checks_remain_independent(self):
        opening=snapshot.unpack(control.derive(encode(world())))
        arrival=deepcopy(opening)
        arrival[5]=[1]
        arrival[6][0][31]=1.03
        for before,after in zip(opening[6],arrival[6],strict=True):
            after[27]=control.loss_step(before[31],before[27])
        billing=[]
        receipt_rows=[]
        for idx,(name,capacity) in enumerate(control.TARGETS.items(),6):
            branch=capacity<1
            row=receipt(short=branch,expense=idx)
            row["before"].update(capacity=bits(capacity),loss=bits(control.LOSS))
            receipt_rows.append(row)
            billing.append(dict(expense=idx,actor=finance_witness.MAJORS.index(name)+1,ordinary=True,
                                errors=[],shortage_path=branch,inlined=dict(direct=5e6 if branch else 0.,fee=2e6)))
        raw=dict(bills=receipt_rows)
        proof=dict(bills=billing)
        out=control.assess(proof,raw,opening,arrival)
        self.assertTrue(out["all_controls_retained"])
        self.assertEqual(out["controls"]["germany"]["capacity_on_arrival"],1.03)
        self.assertTrue(all(r["projected_loss_matches"] for r in out["controls"].values()))
        self.assertFalse(out["combat_path_observed"] or out["blockade_lift_observed"] or out["clean_calibration"])
        receipt_rows[0]["before"]["loss"]=bits(.1)
        billing[1]["inlined"]["direct"]=1.
        billing[2]["inlined"]["fee"]=0.
        out=control.assess(proof,raw,opening,arrival)
        self.assertFalse(out["all_controls_retained"])
        self.assertEqual(out["controls"]["germany"]["errors"],["changed_before_payment"])
        self.assertEqual(out["controls"]["britain"]["errors"],["unexpected_shortage_charge"])
        self.assertEqual(out["controls"]["france"]["errors"],["missing_transport_service_fee"])
