"""ECO-18. One stock update per eligible province, with unknown development.

forecast() consumes a departure only. constrain() intersects possible
development multipliers after a completed step for use on later steps.
"""
from dataclasses import dataclass, replace
from math import frexp, fsum

from . import national
from .config import check, number
from .fleet import single as f
from .transport_timing import _bits, _value


PARAMS = national.EXPECTED
WIDTH = f(PARAMS["province_dev_randomness"])
LOW,HIGH = f(1-WIDTH),f(1+WIDTH)


@dataclass(frozen=True)
class Region:
    key: str
    owner: str
    major: bool
    placed: bool
    ports: tuple
    year: int
    initial: float          # table development before the unrecorded draw
    government: float       # regional factor
    stock: float            # accumulated income in the province store
    effective: float        # opening effective growth of the controlling player
    active_oil: float = 0.  # capacity with the discovery and reserve gates applied
    advance: float = 0.     # effective opening land advance, in percentage points

    def __post_init__(self):
        check(type(self.year) is int and self.year in national.STARTS,"Expected a supported start year")
        check(type(self.major) is bool and type(self.placed) is bool,"Unresolved eligibility")
        check(type(self.ports) is tuple and all(type(k) is str and k for k in (self.key,self.owner,*self.ports)),
              "Unresolved owner or geography")
        for k,lo,hi in (("initial",.001,1e4),("government",.01,10),("stock",-1e13,1e13),
                        ("effective",-1,1),("active_oil",0,1e7),("advance",0,100)):
            number(getattr(self,k),k,lo,hi)
        check(self.stock==f(self.stock),"Expected a saved single-precision stock")

    @property
    def eligible(self):
        return self.placed and self.major


def roster(rows,owners,ports):
    """Require an independent one-to-one ownership and port manifest."""
    check(type(owners) is dict and owners and type(ports) is dict,"Missing world manifests")
    indexed,links = {},{}
    for r in rows:
        check(type(r) is Region and r.key not in indexed and owners.get(r.key)==r.owner,
              "Missing, changed or duplicate province owner")
        indexed[r.key] = r
        for port in r.ports:
            check(port not in links,"Port belongs to more than one province")
            links[port] = r.key
    check(owners.keys()==indexed.keys() and links==ports,"Incomplete province or port coverage")
    return indexed


@dataclass(frozen=True)
class Support:
    """Outer bounds on the original multiplier. Subsequent damage acts on development."""
    low: float = LOW
    high: float = HIGH
    damage: tuple = ()

    def __post_init__(self):
        number(self.low,"lower multiplier",LOW,HIGH)
        number(self.high,"upper multiplier",self.low,HIGH)
        check(f(self.low)==self.low and f(self.high)==self.high,"Use binary32 factor endpoints")
        check(type(self.damage) is tuple and len(self.damage)<=11,"Invalid development history")
        for change in self.damage:
            number(change,"completed increase in front advance",0,100)


def after_front(support,previous,current):
    """Only for a completed, continuing front. A decrease does not restore development."""
    number(previous,"previous advance",0,100)
    number(current,"current advance",0,100)
    increase = f(f(current)-f(previous))
    return support if increase<=0 else replace(support,damage=support.damage+(increase,))


def _development(r,factor,damage):
    dev = f(f(r.initial)*factor)
    for change in damage:
        delta = min(f(dev*f(.02)),f(f(f(change)/100)*dev))
        dev = max(f(.01),f(dev-delta))
    return dev


def _year(year):
    return f(1+f(f((year-1890)/70)*f(PARAMS["province_income_max_modifier"]-1)))


def _income(r,factor,damage):
    dev = _development(r,factor,damage)
    base = f(f(f(f(PARAMS["province_income"])*dev)*f(r.government))*_year(r.year))
    oil = f(f(r.active_oil)*f(PARAMS["oil_capacity_province_income_mod"]))
    front = f(1-f(f(r.advance)/1000))
    return max(f(.01),f(f(f(base+r.stock)+oil)*front))


def _close(r,factor,damage,one_round=False):
    if not r.eligible:
        return r.stock
    amount = _income(r,factor,damage)
    if one_round:
        return f(r.stock+amount*min(f(.1),max(f(-.005),f(r.effective))))
    increment = amount*f(r.effective)
    increment = min(f(amount*f(.1)),max(f(amount*f(-.005)),f(increment)))
    return f(r.stock+increment)


def forecast(r,support=Support()):
    """Project endpoints. A non-singleton has no selected point estimate."""
    ends = [_close(r,v,support.damage) for v in (support.low,support.high)]
    return dict(eligible=r.eligible,low=min(ends),high=max(ends),
                certain=ends[0] if ends[0]==ends[1] else None)


def constrain(r,support,completed_stock,*,one_round=False):
    """All binary32 multipliers in the prior interval yielding the completed stock.

    Integer encoding preserves order on positive floats. The clipped stock
    update is monotone for each sign of effective growth. A gap between
    attainable values must be rejected even if it lies inside the envelope.
    """
    number(completed_stock,"completed stock",-1e13,1e13)
    check(completed_stock==f(completed_stock),"Expected a binary32 outcome")
    start,end = _bits(support.low),_bits(support.high)+1
    sign = -1 if r.effective<0 else 1
    goal = sign*completed_stock
    def edge(strict):
        left,right = start,end
        while left<right:
            i = (left+right)//2
            candidate = sign*_close(r,_value(i),support.damage,one_round)
            if candidate<goal or strict and candidate==goal:
                left = i+1
            else:
                right = i
        return left
    lo,hi = edge(False),edge(True)-1
    return None if hi<lo else replace(support,low=_value(lo),high=_value(hi))


def _group(rows):
    rows = list(rows)
    check(rows and all(r.eligible for r in rows) and len({r.key for r in rows})==len(rows)
          and len({(r.owner,r.year,r.effective) for r in rows})==1,"Expected one eligible owner")
    rate = min(f(.1),max(f(-.005),f(rows[0].effective)))
    return rows,rate


def midpoint(rows):
    """Matched table inputs isolate stock arithmetic from the development draw."""
    rows,rate = _group(rows)
    incomes = [_income(r,1.,()) for r in rows]
    return dict(aggregate=fsum(incomes)*rate,per_province=fsum(_close(r,1.,())-r.stock for r in rows))


def _rounding(limit):
    # Half the widest binary32 spacing across [-limit,limit], including subnormals.
    return 2.**max(-150,frexp(limit)[1]-25) if limit else 0.


def exposure(rows,support):
    """Delta enclosure and rounding budget in local stock dollars, one major power.

    Round product, then add to old stock, then round again. Compare against
    amount * clipped rate with identical, already rounded province returns.
    No screen inversion, central component or national year factor here.
    """
    rows,rate = _group(rows)
    check({r.key for r in rows}==support.keys(),"Unmatched support set")
    low,high,errors,amounts,units = [],[],[],[],[]
    for r in rows:
        domain = support[r.key]
        ends = forecast(r,domain)
        low.append(ends["low"]-r.stock)
        high.append(ends["high"]-r.stock)
        limit = _income(r,domain.high,domain.damage)
        amounts.append(limit)
        units.append(2*_rounding(_income(r,domain.low,domain.damage)))
        product = limit*abs(rate)
        errors.append(_rounding(product)+_rounding(abs(r.stock)+f(product)) if rate else 0.)
    # Every contribution is a multiple of the smallest local spacing. Only
    # quote this additional bound if *all* partial sums are exact in binary64.
    ceiling = fsum(amounts)
    narrowing = abs(rate)*_rounding(ceiling) if ceiling<min(units)*2**53 else None
    return dict(low=fsum(low),high=fsum(high),stock_rounding_bound=fsum(errors),
                domestic_narrowing_bound=narrowing)


def annual(incomes,central,partner,year,difficulty=1.):
    """Sum already-priced province returns. No port count or stock moves here."""
    check(type(year) is int and year in national.STARTS,"Invalid year")
    check(type(difficulty) in (int,float) and difficulty in (1.,1.15,1.3),"Invalid income scale")
    number(central,"dated national base including its stock",0,1e13)
    number(partner,"eligible allied production",0,1e13)
    total = 0.
    for value in incomes:
        number(value,"single province return",f(.01),1e13)
        total += f(value)
    domestic = f(total)
    credit = f(f(partner)*f(PARAMS["medium_nation_province_income_percent"]))
    gross = f(f(domestic+credit)+f(central))
    return dict(regional=domestic,allied=credit,national=f(central),
                annual=f(f(gross*_year(year))*f(difficulty)))


def reprice(rows,support,central,partner,difficulty=1.):
    """Price the current stocks, without another posting. Partner is a separate input."""
    rows,_ = _group(rows)
    check({r.key for r in rows}==support.keys(),"Unmatched income support")
    def endpoint(side):
        values = [_income(r,getattr(support[r.key],side),support[r.key].damage) for r in rows]
        return annual(values,central,partner,rows[0].year,difficulty)
    return dict(low=endpoint("low"),high=endpoint("high"))
