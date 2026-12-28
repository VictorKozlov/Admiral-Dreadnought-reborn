"""ECO-05. Prepare a single detached diagnostic with three capacity controls."""
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from campaign.config import check
from campaign import snapshot
from campaign.fleet import single
from campaign.transport_timing import loss_step
from tools import probe_recovery, verify_study


KEY = "Q007"
DIRECTORY = "transport-payment-786"
ORIGINAL = "c02-opening.bin"
NAME = "c02-shortage.bin"
SPLIT = "controlled-transport-payment"
TARGETS = {"germany":single(.99),"britain":1.,"france":single(1.01)}
LOSS = .125


def derive(raw):
    """Edit only the six identified MessagePack binary32 fields."""
    import lz4.block
    import msgpack

    source = snapshot.unpack(raw)
    check(len(source)==35 and source[1]==53 and source[3]==1940 and source[5]==[0]
          and source[25:28]==[False,False,0] and source[34]==1 and not source[18] and not source[24],
          "Expected the detached 1940 C02 opening")
    players = snapshot.index(source[6],60,"nation")
    check([name for name,row in players.items() if row[2]]==["germany"],"Different player")
    check(all(players[name][4] and players[name][27]==0 and players[name][31]>=1 for name in TARGETS),
          "Expected the original full-service controls")

    size=int.from_bytes(raw[7:11],"big")
    original=lz4.block.decompress(raw[11:],uncompressed_size=size)
    stream=msgpack.Unpacker(raw=True,strict_map_key=False,max_buffer_size=verify_study.save_summary.LIMIT)
    stream.feed(original)
    check(stream.read_array_header()==35,"Unexpected save layout")
    for _ in range(6):
        stream.skip()
    count=stream.read_array_header()
    check(count==len(source[6]),"Changed population map")
    edited=bytearray(original)
    changed=set()
    for index in range(count):
        check(stream.read_array_header()==60 and stream.unpack() is None,"Changed player layout")
        name=snapshot.text_id(stream.unpack())
        check(name==snapshot.text_id(source[6][index][1]),"Changed player order")
        if name not in TARGETS:
            for _ in range(58):
                stream.skip()
            continue
        row=players[name]
        for slot in range(2,60):
            if slot not in (27,31):
                stream.skip()
                continue
            start=stream.tell()
            old=stream.unpack()
            stop=stream.tell()
            check(type(old) is float and old==row[slot] and original[start:stop]==pack(">Bf",0xca,old)
                  and (name,slot) not in changed,"Unexpected transport encoding")
            new=LOSS if slot==27 else TARGETS[name]
            edited[start:stop]=pack(">Bf",0xca,new)
            row[slot]=new
            changed.add((name,slot))
    check(changed=={(name,slot) for name in TARGETS for slot in (27,31)} and len(edited)==size,
          "Incomplete transport adjustment")
    compressed=lz4.block.compress(bytes(edited),store_size=False)
    result=raw[:1]+(len(compressed)+5).to_bytes(4,"big")+raw[5:11]+compressed
    check(snapshot.unpack(result)==source and lz4.block.decompress(result[11:],uncompressed_size=size)==edited,
          "Unexpected derived save content")
    return result


def _receipt(base, derived):
    meta=verify_study.read(verify_study.regular(base.with_suffix(".json")))
    return dict(meta,digest=sha256(derived).hexdigest(),split=SPLIT,base=meta["digest"],
                controls={nation:dict(capacity=cap,income_loss=LOSS) for nation,cap in TARGETS.items()})


def enroll(logs, stock_digest):
    """Create a new approved input outside the live profile and exits."""
    logs=verify_study.folder(Path(logs))
    check(logs.name=="Logs","Expected detached log archive")
    base=verify_study.checked_file(logs/"timing-180"/ORIGINAL)
    pin,_,_=verify_study._opening(base)
    check(pin==stock_digest,"Different protected C02 opening")
    target=logs/DIRECTORY
    target.mkdir()
    verify_study.folder(target)
    data=derive(base.read_bytes())
    probe_recovery._put(target/NAME,data)
    probe_recovery._put((target/NAME).with_suffix(".json"),
                        json.dumps(_receipt(base,data),sort_keys=True,indent=2).encode("ascii"))
    return verify_study.fingerprint(target/NAME)


def checked(opening):
    """Re-derive the registered copy from the separate original archive."""
    source=verify_study.checked_file(Path(opening))
    check(source.name==NAME and source.parent.name==DIRECTORY and source.parent.parent.name=="Logs",
          "Wrong shortage registration")
    base=verify_study.checked_file(source.parent.parent/"timing-180"/ORIGINAL)
    original,_,_=verify_study._opening(base)
    data=source.read_bytes()
    digest=sha256(data).hexdigest()
    stored=verify_study.read(verify_study.regular(source.with_suffix(".json")))
    check(stored==_receipt(base,data) and stored["base"]==original and data==derive(base.read_bytes()),
          "Changed registered shortage copy")
    decoded=snapshot.unpack(data)
    return digest,decoded,verify_study.boundary(decoded,0,opening_capacity=TARGETS["germany"])


def assess(proof,raw,first,last):
    """Bind the controlled inputs to the values sampled at the actual payment."""
    from campaign import expense_operands
    from tools.finance_witness import MAJORS
    before=snapshot.index(first[6],60,"nation")
    after=snapshot.index(last[6],60,"nation")
    calls={entry["expense"]:entry for entry in raw["bills"]}
    result={}
    for country,target in TARGETS.items():
        actor=MAJORS.index(country)+1
        ordinary=[entry for entry in proof["bills"] if entry["actor"]==actor and entry["ordinary"]]
        check(len(ordinary)==1 and before[country][31]==target and before[country][27]==LOSS,
              "Missing controlled ordinary invoice")
        item=ordinary[0]
        input_snapshot=expense_operands.snapshot(calls[item["expense"]]["before"])
        cap,loss=input_snapshot["capacity"],input_snapshot["loss"]
        inlined=item["inlined"]
        errors=list(item["errors"])
        if cap!=target or loss!=LOSS:
            errors.append("changed_before_payment")
        if item["shortage_path"]!=(target<1) or (inlined["direct"]>0)!=(target<1):
            errors.append("unexpected_shortage_charge")
        if inlined["fee"]<=0:
            errors.append("missing_transport_service_fee")
        projected_loss=loss_step(cap,loss)
        saved_loss=after[country][27]
        result[country]=dict(target_capacity=target,opening_loss=LOSS,capacity_at_payment=cap,
                             loss_at_payment=loss,direct_bill=inlined["direct"],
                             service_fee=inlined["fee"],capacity_on_arrival=after[country][31],
                             loss_on_arrival=saved_loss,projected_loss_from_pricing=projected_loss,
                             projected_loss_matches=saved_loss==projected_loss,errors=errors)
    return dict(controls=result,all_controls_retained=all(not x["errors"] for x in result.values()),
                combat_path_observed=False,blockade_lift_observed=False,clean_calibration=False)
