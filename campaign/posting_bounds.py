"""Arithmetic sensitivity of the Italy 1920 posting. Not a native invoice.

Each modeled operation admits its real or rounded-to-binary32 result. This is
an outer bound for this expression tree only. The caller supplies observed
aggregate bills and a hypothesis for upkeep expiry and the gross loss count.
"""
from dataclasses import dataclass
from math import inf, isfinite, nextafter

from .config import check, number
from .fleet import single
from .income_calibration import _display


@dataclass(frozen=True)
class Band:
    low: float
    high: float

    def __post_init__(self):
        check(isfinite(self.low) and isfinite(self.high) and self.low <= self.high, "Invalid interval")

    def limits(self):
        return [self.low,self.high]

    def overlaps(self, b):
        return self.low <= b.high and b.low <= self.high

    def __add__(self, b):
        b = band(b)
        return rounded(self.low + b.low, self.high + b.high)

    __radd__ = __add__

    def __sub__(self, b):
        b = band(b)
        return rounded(self.low - b.high, self.high - b.low)

    def __rsub__(self, b):
        return band(b) - self

    def __mul__(self, b):
        edges = [x*y for x in self.limits() for y in band(b).limits()]
        return rounded(min(edges),max(edges))

    __rmul__ = __mul__

    def __truediv__(self, b):
        b = band(b)
        check(b.low>0, "Nonpositive divisor")
        edges = [x/y for x in self.limits() for y in b.limits()]
        return rounded(min(edges),max(edges))

    def __rtruediv__(self, b):
        return band(b) / self


def rounded(a,b):
    a,b = nextafter(a,-inf),nextafter(b,inf)
    return Band(min(a,single(a)),max(b,single(b)))


def band(x):
    return x if isinstance(x,Band) else rounded(x,x)


def display(x):
    number(x,"quoted expense",0,10**13,True)
    # Structurally absent job categories are zero for this calibration.
    if not x:
        return Band(0.,0.)
    return Band(*_display(dict(value=x,step=10**max(0,len(str(x))-7))))


def blend(a,b,t):
    """The branch is fixed for each input used by this study."""
    t = band(t)
    t = Band(max(0.,min(1.,t.low)),max(0.,min(1.,t.high)))
    return band(a)+(band(b)-a)*t


def training(assigned,pool,gdp):
    number(assigned,"assigned",0,1_000_000,True)
    number(pool,"pool",0,1_000_000,True)
    active = assigned+1
    weight = blend(1,.05,band(pool)/(2*active))
    return (active+pool*weight)*5500*.25*blend(.75,5,gdp/5e12)


def crews(row):
    """Candidate integers from the two *opening* displays only, no treasury.

    The ceiling is strictly increasing. After the pool clamp it increases
    even faster, since the discount shrinks as required crew rises.
    """
    target = display(row["expenses"]["training"])
    g = display(row["gdp"])
    pool = row["crew"]

    def edge(upper):
        lo,hi = 0,1_000_001
        while lo<hi:
            k = (lo+hi)//2
            fee = training(k,pool,g)
            crossed = fee.low>target.high if upper else fee.high>=target.low
            if crossed:
                hi=k
            else:
                lo=k+1
        return lo
    first,end = edge(False),edge(True)
    check(0<first<end<=1_000_000, "Unidentified crew range")
    return first,end-1


def capacity_effect(c,loss):
    return (1+band(.25)*(band(c)-1) if c>=1 else 1-band(loss))


def annual(row):
    return display(row["gdp"])/((1+band(row["wealth"]))*capacity_effect(row["ratio"],row["loss"]))


def army(home,total):
    # 1920 Italy has full funding, a small home population and saturated income.
    home,total = band(home),band(total)
    return (home+(total-home)*.05)*.35*.015*10000*blend(.75,1.35,total/750_000_000)


def price(row, assigned, order, local_delta, total_population, drop_upkeep, *,
          loss_count=1, replace_capacity=None, replace_loss=None, waive_state_loss=False,
          displayed_army=False):
    """Propagate monetary reads and evaluated operations, leaving event cash outside."""
    check(type(loss_count) is int and loss_count in (0,1,2), "Invalid number of bills")
    check(all(type(x) is bool for x in (drop_upkeep, waive_state_loss, displayed_army)),
          "Expected explicit switches")
    number(order,"signed policy",-1,1)
    number(total_population,"settlement population",row["home"],200e6)
    c = row["ratio"] if replace_capacity is None else replace_capacity
    ell = row["loss"] if replace_loss is None else replace_loss
    number(c,"capacity",0,2)
    number(ell,"loss",0,.5)
    check(ell==0 or ell>=.01, "Expected a material loss or zero")
    n = annual(row)+local_delta
    state = n*(1+band(row["wealth"]))*capacity_effect(c,0 if waive_state_loss else ell)
    check(1e11 < n.low <= n.high < 1e12 and state.low > (row["home"]+1)*1000 and
          state.high<5e12 and row["growth_loss"]==0,"Outside conditional branch")
    rate = band(row["raw"])+blend(-.002,.0017,c)
    monthly = 1+rate
    power = rounded(monthly.low**12,monthly.high**12)
    repeated = band(1)
    for _ in range(12):
        repeated = repeated*monthly
    projection = state*Band(min(power.low,repeated.low),max(power.high,repeated.high))
    share = 4*((band(1.75)+1.07)/2)*(1-2*band(.01))/100
    troops = display(row["army"]) if displayed_army else army(row["home"],total_population)
    funds = (projection-troops)*share/12
    training_fee = training(assigned,row["crew"],state)
    ordinary = n*.0015*blend(1.25,.75,band(c)/2)*blend(1,.75,n/1e12)*blend(.75,1.875,state/5e12)*(1+band(order))/2
    direct = n/12*share*ell*.5 if c<1 and ell>0 else Band(0.,0.)
    e = row["expenses"]
    upkeep = display(e["upkeep"])
    if drop_upkeep:
        upkeep = upkeep/1.2
    research = funds*blend(1,.35,n/1e12)*.5
    charges = (research+ordinary+loss_count*direct+training_fee+
               upkeep+display(e["construction"])+display(e["commissioning"]))
    return dict(net=funds-charges,allocation=funds,army=troops,direct=direct,
                ordinary=ordinary,training=training_fee,research=research,upkeep=upkeep,
                expenses=charges,gdp=state)
