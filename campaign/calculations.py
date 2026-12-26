"""Trusted cost implementations. JSON selects a known name, never executable code."""
from dataclasses import dataclass
from math import isfinite
from .evidence import fingerprint


@dataclass(frozen=True, slots=True)
class ShippingCost:
    annual: float
    capacity: float
    investment: float
    amount: float


def reference(view):
    return view.amount


def remove_idle_charge(view):
    """Experimental replacement. Remove the half charge at zero investment."""
    if view.investment<=0:
        return 0.
    return view.amount * (2 * view.investment / (1 + view.investment))


CONTRACT = "shipping/1"
REGISTRY = {"reference": (CONTRACT, "1", reference),
            "no_idle_charge": (CONTRACT, "1", remove_idle_charge)}


def implementation(name):
    if not isinstance(name,str) or name not in REGISTRY:
        raise ValueError("Unknown shipping implementation")
    contract,version,fn=REGISTRY[name]
    if contract!=CONTRACT:
        raise ValueError("Incompatible shipping contract")
    return version,fn


def describe(name):
    version,fn=implementation(name)
    return dict(id=name,contract=CONTRACT,version=version,implementation=fn.__qualname__,
                source_sha256=fingerprint(fn.__code__.co_filename))


def charge(name,investment,row):
    _,fn=implementation(name)
    v=ShippingCost(row["annual"],row["capacity"],investment,row["shipping"])
    amount=fn(v)
    if type(amount) not in (float,int) or not isfinite(amount) or amount<0:
        raise ValueError("Invalid shipping cost from "+name)
    if amount!=v.amount:
        row["expenses"]+=amount-v.amount
        row["shipping"]=amount
        row["net"]=row["budget"]-row["expenses"]
        row["cash"]=row["opening"]+row["net"]
    return row
