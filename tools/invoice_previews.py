"""ECO-03. Test a shared expense basis across the released Italian slider views.

This is a retrospective calculation on public calibration inputs. A quoted
line tuple, even if unique, is not evidence of an actual gross payment.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json

from campaign import invoice_rollup as inv, posting_bounds, settlement1920 as stock
from campaign import transport_timing as bits
from campaign.config import check
from campaign.fleet import single as f
from . import invoice_study as base


@dataclass(frozen=True)
class View:
    fee: int
    total: int
    monthly: int
    direct: int | None
    inherited: bool


@dataclass(frozen=True)
class Fit:
    annual: float
    allocation: float
    lines: tuple
    fleet: tuple
    subtotal: float
    inherited: bool
    fixed: bool
    relaxed: bool
    alternate: bool
    changed_group: bool
    alternate_group: bool
    required_steps: int | None


def views(row):
    """Keep each distinct full extra constraint once, strongest reading first."""
    found = {}
    skipped = repeats = 0
    for inherited, pages in ((True, row["pages"][:-1]), (False, row["previews"])):
        for page in pages:
            check(type(page) is dict and "monthly" in page, "Missing monthly reading")
            if "fee" not in page and "total" not in page:
                skipped += 1
                continue
            check("fee" in page and "total" in page, "Partial fee and total pair")
            if inherited:
                check(page["kind"] in ("neutral", "postchoice", "arrival") and "direct" in page,
                      "Unsupported inherited order")
            key = page["fee"], page["total"], page["monthly"]
            for label in key:
                base.candidates(label, expanded=False)
            direct = page.get("direct")
            if "direct" in page:
                base.candidates(direct, expanded=False)
            if key in found:
                old = found[key]
                check(direct is None or old.direct is None or old.direct == direct, "Conflicting direct bill")
                repeats += 1
                if direct is not None and old.direct is None:
                    found[key] = View(*key, direct, old.inherited)
            else:
                found[key] = View(*key, direct, inherited)
    return tuple(found.values()), dict(inherited=sum(v.inherited for v in found.values()),
                                       previews=sum(not v.inherited for v in found.values()),
                                       duplicate_full=repeats, missing_fee_and_total=skipped)


@lru_cache(maxsize=512, typed=True)
def preimages(total, fee):
    """Positive binary32 subtotals s near this scale with round32(s + fee) == total."""
    inv.scalar(total, "expense total")
    inv.scalar(fee, "renewal fee")
    check(1e6 <= total <= 1e13 and 0 <= fee <= total * .9, "Outside the measured scale")
    index = bits._bits(total)
    lo = (bits._value(index - 1) + total) * .5 - fee
    hi = (bits._value(index + 1) + total) * .5 - fee
    # Include both endpoints and check the actual tie direction by re-adding.
    start, stop = bits._bits(lo) - 1, bits._bits(hi) + 1
    check(0 < start < stop < start + 32, "Unbounded inverse price interval")
    return frozenset(bits._value(i) for i in range(start, stop + 1)
                     if inv.add(bits._value(i), fee) == total)


def _allowed(view, allocation, direct, old_fee, wide):
    def menu(label):
        return base.candidates(label, expanded=wide)
    if view.direct is not None and direct not in menu(view.direct):
        return frozenset()
    fees = menu(view.fee)
    if view.inherited:
        # The opening save contains this order. Ad hoc previews have no such
        # support. A displayed percentage-point movement is not a signed order.
        if old_fee not in fees:
            return frozenset()
        fees = [old_fee]
    nets = menu(view.monthly)
    return frozenset(s for total in menu(view.total) if f(allocation - total) in nets
                     for fee in fees for s in preimages(total, fee))


def match(subtotal, supports):
    """Exact shared pre-fee subtotal vs independent deviations of at most one step."""
    inv.scalar(subtotal, "subtotal")
    check(1e6 <= subtotal <= 1e13, "Unsupported subtotal")
    index = bits._bits(subtotal)
    neighbors = {bits._value(index - 1), bits._value(index + 1)}
    fixed = all(subtotal in choices for choices in supports)
    relaxed = all(subtotal in choices or neighbors.intersection(choices) for choices in supports)
    alternate = relaxed and any(neighbors.intersection(choices) for choices in supports)
    return fixed, relaxed, alternate


def minimum_steps(subtotal, supports):
    """Smallest common radius allowing each extra view its own subtotal."""
    if any(not choices for choices in supports):
        return None
    here = bits._bits(subtotal)
    return max((min(abs(bits._bits(v) - here) for v in choices) for choices in supports), default=0)


def neighboring_groups(lines, amounts):
    """Change just one positive fleet group by one float, inside its label."""
    changes = set()
    for name in inv.GROUPS:
        if lines[name] == 0:
            continue
        index = bits._bits(lines[name])
        for direction in (-1, 1):
            candidate = bits._value(index + direction)
            if candidate in amounts[name]:
                changed = dict(lines, fee=0., **{name: candidate})
                changes.add(inv.total_expenses(changed))
    # A changed group can produce the very same rounded subtotal.
    return changes


def fits(row, screen, extra, wide):
    """Enumerate joint quote tuples before consulting a single closing balance."""
    def menu(label):
        return base.candidates(label, expanded=wide)
    check(inv.ORDER[-3:] == ("fee", "ammunition", "fuel") and
          row["expenses"]["ammunition"] == row["expenses"]["fuel"] == 0,
          "Nonzero or reordered charge after renewal")
    allowed = {k: menu(row[k]) for k in ("gdp", "army", "budget", "netState")}
    amounts = {k: menu(v) for k, v in row["expenses"].items()}
    net = menu(row["pages"][-1]["monthly"])
    options = list(product(*(amounts[k] for k in inv.GROUPS)))
    empty = dict.fromkeys(inv.GROUPS, 0.)
    seen = set()
    out = []
    for annual in base._annual_floats(*posting_bounds.annual(row).limits()):
        for army in allowed["army"]:
            terms = base._parts(row, screen, annual, army)
            state, allocation = terms["state"], terms["budget"]
            if (state not in allowed["gdp"] or f(state - army) not in allowed["netState"]
                    or allocation not in allowed["budget"] or (annual, allocation) in seen):
                continue
            seen.add((annual, allocation))
            draft = inv.invoice(terms, empty)["lines"]
            if not all(draft[k] in amounts[k] for k in inv.ORDER if k not in inv.GROUPS):
                continue
            old = inv.invoice(dict(terms, transport=row["policy"]), empty)["lines"]["fee"]
            support = [_allowed(v, allocation, draft["direct"], old, wide) for v in extra]
            for fleet in options:
                lines = dict(draft, **dict(zip(inv.GROUPS, fleet)))
                total = inv.total_expenses(lines)
                if total not in amounts["total"] or f(allocation - total) not in net:
                    continue
                sub = inv.total_expenses(dict(lines, fee=0.))
                check(inv.add(sub, draft["fee"]) == total, "Missing charge after renewal")
                inherited = all(sub in s for v, s in zip(extra, support) if v.inherited)
                alternatives = neighboring_groups(lines, amounts) if extra else set()
                varied = all(sub in s or s.intersection(alternatives) for s in support)
                possible = varied and any(s.intersection(alternatives) for s in support)
                out.append(Fit(annual, allocation, tuple(lines[k] for k in inv.ORDER), fleet,
                               sub, inherited, *match(sub, support), varied, possible, minimum_steps(sub, support)))
    return tuple(out)


def _payment_inputs(row, screen, move, annual):
    # Same bounded pricing exercise as ECO-17. Only the regional increment
    # and the population-conditioned army interval enter from the next date.
    ulp = bits._value(bits._bits(annual) + 1) - annual
    center = annual + move["regional"]
    for later in base._annual_floats(center - ulp / 2, center + ulp / 2):
        for army in base._annual_floats(*move["bounds"]["army"]):
            yield army, base._parts(row, screen, later, army)


def postings(row, screen, move, pool):
    """Map each quote support to all candidate credits before matching balances."""
    fleet_sets = {}
    for item in pool:
        fleet_sets.setdefault(item.annual, set()).add(item.fleet)
    output = set()
    empty = dict.fromkeys(inv.GROUPS, 0.)
    for annual, options in fleet_sets.items():
        charges = {}
        for _, terms in _payment_inputs(row, screen, move, annual):
            draft = inv.invoice(terms, empty)["lines"]
            key = tuple(draft[k] for k in inv.ORDER if k not in inv.GROUPS)
            if key not in charges:
                distinct = {}
                for amounts in options:
                    fleet = dict(zip(inv.GROUPS, amounts))
                    if row["turn"] == 0:
                        fleet["upkeep"] = inv.div(fleet["upkeep"], 1.2)
                    distinct[amounts] = inv.total_expenses(dict(draft, **fleet))
                charges[key] = distinct
            output.update((annual, amounts, f(terms["budget"] - charge))
                          for amounts, charge in charges[key].items())
    return output


def _lines(pool):
    return len({p.lines for p in pool})


def _support(row, screen, move, pool, extra):
    stable = [p for p in pool if p.fixed]
    fixed_rows = {p.lines for p in stable}
    result = dict(last_only=_lines(pool), last_only_fleet_tuples=len({p.fleet for p in pool}),
                  plus_inherited=_lines(p for p in pool if p.inherited),
                  all_fixed=len(fixed_rows), one_step=_lines(p for p in pool if p.relaxed),
                  one_group_step=_lines(p for p in pool if p.changed_group),
                  fixed_also_allows_group_change=_lines(p for p in stable if p.alternate_group) if extra else None,
                  fixed_also_allows_drift=_lines(p for p in stable if p.alternate) if extra else None,
                  fixed_subtotals=len({p.subtotal for p in stable}),
                  fixed_fleet_tuples=len({p.fleet for p in stable}), settlement=None)
    if move is not None:
        all_postings = postings(row, screen, move, pool)
        all_credits = {credit for _, _, credit in all_postings}
        # The later pricing model carries only annual income and fleet prices
        # from each opening fit. Retain their pairing when dropping candidates.
        distances = {}
        for item in pool:
            if item.required_steps is not None:
                k = item.annual, item.fleet
                distances[k] = min(distances.get(k, item.required_steps), item.required_steps)
        support = {(a, g, c) for a, g, c in all_postings if distances.get((a, g)) == 0}
        credits = {credit for _, _, credit in support}
        attainable = {inv.add(row["funds"], credit) for credit in credits}
        removed = []
        for credit in sorted(all_credits - credits):
            options = [distances[a, g] for a, g, c in all_postings if c == credit and (a, g) in distances]
            removed.append(dict(amount=credit, minimum_subtotal_steps=min(options, default=None)))
        # Only here may the calibrated closing balance be inspected.
        matches = [r for r in support if inv.add(row["funds"], r[2]) == move["closing"]]
        prior_matches = sum(inv.add(row["funds"], c) == move["closing"] for c in all_credits)
        result["settlement"] = dict(last_only_credits=len(all_credits), excluded_credits=removed,
                                    last_only_credits_matching_balance=prior_matches,
                                    credits=len(credits), balances=len(attainable),
                                    credits_matching_balance=len({r[2] for r in matches}),
                                    fleet_tuples_matching_balance=len({r[1] for r in matches}))
    return result


def cohort(changed_rate):
    """Two constructed, unloaded surface price paths. No hull identities inferred."""
    check(changed_rate in (5790545.5, 5790546.), "Unsupported witness")
    # Seventeen continuing builds, and four which move into commissioning.
    fixed = [18_000_000.] * 16 + [33_596_480.]
    x, y, z, w = 46_836_896., changed_rate, 8_224_277., 5_488_682.
    ongoing = [(x, y, z, w), (y, z, w), (y, z, w), (w,), ()]
    fitting = [(), (x,), (x,), (x, y, z), (w, z)]
    # Hypothetical joint prices at the reported scale. Apply the existing
    # aggregate January expiry assumption only. Follow-on prices are controls.
    upkeep = [55_989_440., 46_657_864., 46_657_864., 46_657_864., 51_292_948.]
    check(inv.div(upkeep[0], 1.2) == upkeep[1], "January price relation")
    result = []
    for builds, commissions, charge in zip(ongoing, fitting, upkeep, strict=True):
        amounts = fixed + list(builds)
        paid = [inv.mul(.7, rate) for rate in commissions]
        result.append((len(amounts), len(paid), (charge, inv.group_sum(amounts), 0.,
                                                 inv.group_sum(paid), 0.)))
    return result


def _witness(rows, study, pools):
    """Exhibit a collision, not a reconstruction of the installed prices."""
    variants = []
    for rate in (5_790_545.5, 5_790_546.):
        path = cohort(rate)
        for (builders, commissions, amounts), row, pool in zip(path, rows, pools, strict=True):
            check((builders, commissions, 116 - builders - commissions) ==
                  (row["building"], row["commissioning"], row["active"]) and row["work"] < row["limit"],
                  "Different fleet count or workload")
            check(any(p.fixed and p.fleet == amounts for p in pool), "Incompatible witness group")
        i = 3
        row, screen, move = rows[i], study["screens"][i], study["moves"][i]
        fleet = dict(zip(inv.GROUPS, path[i][2]))
        # Choose common inputs from the quote and post-growth domains before
        # checking the balance. No change to payment timing or to the controls.
        annual, army = 731_588_132_864., 1_994_718_592.
        terms = base._parts(row, screen, annual, army)
        check(army in base.candidates(row["army"], expanded=False) and
              f(terms["state"] - army) in base.candidates(row["netState"], expanded=False)
              and any(p.fixed and p.fleet == path[i][2] and p.annual == annual and
                      p.allocation == terms["budget"] for p in pools[i]), "Unmatched quote terms")
        # A zero display supplies the zero charge only. Never recover its signed
        # policy from the rounded preview. The other two views use saved orders.
        zero, = (p for p in row["previews"] if p["fee"] == 0)
        quotes = []
        for page, order in ((zero, None), (row["pages"][0], row["policy"]),
                            (row["pages"][-1], screen["policy"])):
            lines = inv.invoice(dict(terms, transport=order if order is not None else 0.), fleet)["lines"]
            if order is None:
                lines["fee"] = 0.
            total = inv.total_expenses(lines)
            quote = dict(fee=lines["fee"], total=total, monthly=f(terms["budget"] - total))
            check(all(value in base.candidates(page[k], expanded=False) for k, value in quote.items()),
                  "Preview mismatch")
            quotes.append(quote)
        after = next((t for a, t in _payment_inputs(row, screen, move, annual)
                      if t["annual"] == 737_242_054_656. and a == 1_995_308_800.), None)
        check(after is not None, "Unavailable price inputs")
        invoice = inv.invoice(after, fleet)
        variants.append(dict(base_installment=rate, individual_commission=inv.mul(.7, rate),
                             commissioning=fleet["commissioning"], quotes=quotes,
                             allocation=after["budget"], expenses=invoice["expenses"],
                             income=invoice["income"], closing=inv.add(row["funds"], invoice["income"])))
    left, right = variants
    check(bits._bits(right["base_installment"]) - bits._bits(left["base_installment"]) == 1 and
          left["commissioning"] != right["commissioning"] and
          all(left[k] == right[k] for k in ("quotes", "allocation", "expenses", "income", "closing"))
          and left["closing"] == move["closing"], "Missing indistinguishability witness")
    return dict(source="constructed-price-counterexample", episode="hard-april",
                matched_quote_months=5, settlement_months_compared=1, assumed_other_writes=0,
                observed_other_writes=None, actual_hull_prices=None, variants=variants)


def report():
    data = stock.evidence()
    output = {}
    for arm, rows in data["arms"].items():
        study = stock.study(rows)
        panels, narrow = [], []
        for i, (row, screen) in enumerate(zip(rows, study["screens"], strict=True)):
            move = study["moves"][i] if i < len(study["moves"]) else None
            extra, counts = views(row)
            panel = dict(month=i + 1, additional=counts)
            for wide, key in ((False, "half_step"), (True, "envelope")):
                pool = fits(row, screen, extra, wide)
                panel[key] = _support(row, screen, move, pool, extra)
                if not wide:
                    narrow.append(pool)
            panels.append(panel)
        output[arm] = panels
        if arm == "hard":
            witness = _witness(rows, study, narrow)
    return dict(schema=1, build=data["build"], split="retrospective-calibration",
                inputs="italy-1920", campaigns=len(output), arms=output,
                witness=witness, gross_payments_verified=False, holdout_eligible=False,
                identified_transfers=None)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
