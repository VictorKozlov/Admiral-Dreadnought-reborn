"""Explicitly register trusted local decision code here. Scenario files only select names."""
from dataclasses import dataclass
from math import isfinite
from .evidence import fingerprint


@dataclass(frozen=True, slots=True)
class Decision:
    nation: str
    step: int
    at_war: bool
    cash: float
    budget: float
    other_cost: float
    research_at_setting: float
    requested: float


def fixed(view):
    return view.requested


def buffer(view):
    """Protect the current commitments and three further months of bills."""
    if view.research_at_setting <= 0:
        return view.requested
    room = max(0., view.cash + view.budget - 4 * view.other_cost)
    return view.requested * min(1., room / view.research_at_setting)


def ceiling(view):
    return min(view.requested, .4)


REGISTRY = {"fixed": ("1", fixed), "buffer": ("1", buffer), "ceiling": ("1", ceiling)}


def choose(name, view):
    _, fn = REGISTRY[name]
    value = fn(view)
    if type(value) not in (float, int) or not isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"Invalid research decision from {name} at {view.nation}/{view.step}")
    return float(value)


def describe(name):
    version, fn = REGISTRY[name]
    return dict(id=name, version=version, implementation=fn.__qualname__,
                source_sha256=fingerprint(fn.__code__.co_filename))
