"""PERF-15. Ordered synthetic replay of three box queries and renderer membership.

All objects here are immutable Python records. No Unity work is executed.
"""
from dataclasses import dataclass
from gc import get_stats
from statistics import median
from time import perf_counter_ns, process_time_ns

from .config import check, number
from .fleet import single


@dataclass(frozen=True)
class View:
    """One witnessed instant, with an explicit mutation ticket and ordered hierarchy.

    Each node carries zero or more collider slots and a pair of synthetic border
    selectors. A tuple of stable local slots stands in for the engine references.
    """
    owner: int
    generation: int
    frame: int
    trusted: bool
    nodes: tuple[tuple[int,bool,bool], ...]

    def __post_init__(self):
        for value in (self.owner,self.generation,self.frame):
            number(value,"snapshot marker",0,2**31-1,True)
        check(type(self.trusted) is bool and type(self.nodes) is tuple and
              1 <= len(self.nodes) <= 8192, "Require bounded immutable scene")
        for node in self.nodes:
            check(type(node) is tuple and len(node) == 3 and all(type(x) is bool for x in node[1:]),
                  "Require immutable selectors")
            number(node[0],"collider slots",0,16,True)


@dataclass(frozen=True)
class Work:
    before: View
    left: View
    right: View
    levels: tuple[tuple[int | None,...], ...]
    draws: tuple[int,...]

    def __post_init__(self):
        check(all(type(v) is View for v in (self.before,self.left,self.right)), "Invalid snapshots")
        check(type(self.levels) is tuple and 1 <= len(self.levels) <= 8, "Invalid level count")
        for level in self.levels:
            check(type(level) is tuple and len(level) <= 4096,"Invalid renderer sequence")
            for key in level:
                if key is not None:
                    number(key,"synthetic stable renderer",1,2**31-1,True)
        check(type(self.draws) is tuple and len(self.draws) <= 256,"Bad draw tape")
        for value in self.draws:
            number(value,"synthetic draw",0,2**31-1,True)


def _boxes(view):
    return tuple((i,j) for i,node in enumerate(view.nodes) if node[0] for j in range(node[0]))


def _levels(levels, use_index):
    output = []
    for level in levels:
        members = []
        seen = set() if use_index else members
        for key in level:
            if key is not None and key not in seen:
                if use_index:
                    seen.add(key)
                members.append(key)
        output.append(tuple(members))
    return tuple(output)


def replay(work, *, reuse=False, index=False):
    """Keep writes, filters, synthetic draws and final callback in order.

    Only the narrowly adjacent right-hand query can reuse the previous list.
    The immutable sequence identity is stronger than any observed game guard.
    """
    check(type(work) is Work and type(reuse) is type(index) is bool, "Unexpected replay input")
    before, left, right = work.before,work.left,work.right
    first = _boxes(before)
    seen = _boxes(left)
    side_a = tuple(key for key in seen if left.nodes[key[0]][1])
    eligible = (reuse and left.trusted and right.trusted and left.owner == right.owner and
                left.frame == right.frame and left.generation == right.generation and
                left.nodes is right.nodes)
    final = seen if eligible else _boxes(right)
    side_b = tuple(key for key in final if right.nodes[key[0]][2])
    result = _levels(work.levels,index)
    # The fake-deck effect and draw tokens deliberately remain observable
    # even when every collider and every renderer list is empty.
    writes = (("deck",first),("fake",before.generation),("left",side_a),("right",side_b),
              ("draws",work.draws),("callback",result))
    visits = len(before.nodes)+len(left.nodes)+(0 if eligible else len(right.nodes))
    return writes,dict(queries=3-int(eligible), traversed=visits, reused=eligible)


def membership(levels):
    """Logical counts for fresh lists. No equivalence between a hash probe and a comparison."""
    queries = comparisons = added = 0
    for level in levels:
        positions = {}
        for key in level:
            if key is not None:
                queries += 1
                comparisons += positions.get(key,len(positions))
                if key not in positions:
                    added += 1
                    positions[key] = len(positions)+1
    return dict(contains=queries, adds=added, list_comparisons=comparisons,
                indexed_tests=queries, indexed_adds=added, fresh_indexes=len(levels))


def compare(workload):
    check(type(workload) is tuple and 1 <= len(workload) <= 1000, "Unexpected shape panel")
    before = after = hits = 0
    levels = []
    for work in workload:
        writes, limits = replay(work)
        checked, actual = replay(work,reuse=True)
        check(checked == writes and replay(work,index=True)[0] == writes and
              replay(work,reuse=True,index=True)[0] == writes,"Candidate changed ordered outputs")
        before += limits["traversed"]
        after += actual["traversed"]
        hits += actual["reused"]
        levels.extend(work.levels)
    return dict(shapes=len(workload), baseline_queries=len(workload)*3,
                candidate_queries=len(workload)*3-hits, guarded_hits=hits,
                baseline_node_visits=before, candidate_node_visits=after,
                renderer_membership=membership(levels), equal_ordered_outputs=True,
                game_equality=None, game_saving_ms=None)


def read_pair(tonnage, first, second=None):
    """Uninterrupted 15→16/17/18 pressure screen for two *supplied* reads."""
    number(tonnage,"tonnage",1,1e7)
    number(first,"first weight",0,1e7)
    t = single(tonnage)
    if single(first) < single(t*single(.992)):
        check(second is None,"The addition path has already left this straight-line screen")
        return 16
    number(second,"second weight",0,1e7)
    return 17 if single(second)>single(t*single(1.001)) else 18


def counterexamples():
    """Adversarial synthetic controls. They make no claim about the historical ship's state."""
    left = View(1,1,0,True,((2,False,True),(0,True,False)))
    right = View(1,2,0,True,tuple(reversed(left.nodes)))
    levels = ((2,1,2,None,3,1),(3,1))
    a = Work(left,left,left,levels,(3,1,4))
    b = Work(left,left,right,levels,(1,5,9))
    clean = replay(a)[0]
    ordered = replay(b)[0]
    guarded, counts = replay(b,reuse=True,index=True)
    check(ordered == guarded and not counts["reused"], "Unexpected stale view")
    # Same component counts with changed traversal order. A count-only cache
    # would use the obsolete slot positions. Reusing the entire refresh
    # would additionally skip a draw sequence and a callback.
    raw = single(13000*single(1.001))

    def total(weights):
        acc = 0.
        for w in weights:
            acc = single(acc+single(w))
        return acc
    big_first = total((raw,.0004,.0004))
    small_first = total((.0004,.0004,raw))
    stale = tuple(slot for slot in _boxes(left) if right.nodes[slot[0]][2])
    return dict(synthetic=True, stale_right_slot=stale != ordered[3][1],
                preserved_renderer_order=guarded[-1][1] == ((2,1,3),(3,1)),
                two_refreshes=dict(draws=len(clean[4][1]+ordered[4][1]), callbacks=2),
                dropped_refresh=dict(draws=len(clean[4][1]), callbacks=1),
                changed_read=dict(first=big_first, second=small_first,
                                  fresh_path=read_pair(13000,big_first,small_first),
                                  stale_path=read_pair(13000,big_first,big_first)))


def _quantile(values, p):
    ordered = sorted(values)
    at = (len(values)-1)*p
    lo = int(at)
    return ordered[lo]+(ordered[min(lo+1,len(values)-1)]-ordered[lo])*(at-lo)


def measure(workload, *, pairs=32, batches=4):
    """Optional complete Python replay timings. The two changes are measured separately."""
    number(pairs,"pairs",8,80,True)
    number(batches,"batches",1,32,True)
    check(pairs%2 == 0, "Balanced order required")
    proof = compare(workload)
    results = {}
    for label in ("adjacent_query","membership"):
        def sample(candidate):
            reuse = candidate and label == "adjacent_query"
            index = candidate and label == "membership"
            checksum = 0
            prior = sum(row["collections"] for row in get_stats())
            cpu0 = process_time_ns()
            t0 = perf_counter_ns()
            for _ in range(batches):
                for row in workload:
                    writes,_counts = replay(row,reuse=reuse,index=index)
                    checksum += len(writes[0][1])+len(writes[2][1])+len(writes[3][1])+len(writes[-1][1])
            ns = perf_counter_ns()-t0
            cpu = process_time_ns()-cpu0
            return dict(wall_ns=ns, process_ns=cpu, checksum=checksum,
                        collections=sum(r["collections"] for r in get_stats())-prior)

        rows = []
        for i in range(-4,pairs):
            a,b = (sample(flag) for flag in ((True,False) if i%2 else (False,True)))
            control,changed = (b,a) if i%2 else (a,b)
            check(control["checksum"] == changed["checksum"],"Changed timing replay")
            if i>=0:
                rows.append((control,changed))
        scale = batches*1e6
        delta = [(base["wall_ns"]-opt["wall_ns"])/scale for base,opt in rows]
        results[label] = dict(control_ms=median(a["wall_ns"] for a,_ in rows)/scale,
                              candidate_ms=median(b["wall_ns"] for _,b in rows)/scale,
                              paired_saving_ms=median(delta), p05_ms=_quantile(delta,.05),
                              p95_ms=_quantile(delta,.95), control_first_ms=median(delta[::2]),
                              candidate_first_ms=median(delta[1::2]),
                              paired_process_ms=median(a["process_ns"]-b["process_ns"] for a,b in rows)/scale,
                              collections=sum(a["collections"]+b["collections"] for a,b in rows),
                              rows=rows)
    return dict(domain="python-only", per="complete panel", pairs=pairs, batches=batches,
                controls=proof, results=results, game_saving_ms=None)
