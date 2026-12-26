"""Read trusted schema 53 snapshots locally. Never write to a save."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from economy.model import B, Inputs, capacity_factor, effective, government, run, summary
from save_summary import LIMIT, decode, require, summary as check_layout


def majors(data):
    check_layout(data)
    require(data[1] == 53)
    records = [p for p in data[6] if p[4]]
    require(len(records) > 1 and sum(p[2] is True for p in records) == 1)
    for p in records:
        require(isinstance(p[1], bytes) and type(p[2]) is bool)
        require(all(type(p[i]) in (float, int) and isfinite(p[i])
                    for i in (6, 7, 10, 11, 14, 15, 17, 18, 24, 26, 27, 28, 29, 30, 31)))
        require(p[10] in range(3) and p[11] in range(5) and type(p[49]) is bool)
    by_name = {p[1]: p for p in records}
    require(len(records) == len(by_name))
    return by_name


def from_record(p, annual):
    # Annual income and army/fleet/yard costs are NOT stored here as complete totals.
    return replace(Inputs(), annual=annual, gov=government(int(p[10]), int(p[11])),
                   budget_mod=p[6], wealth=p[14], cash=p[7], raw_growth=p[15], tech=p[24]/100,
                   training=p[26], transport=p[30], loss_income=p[27], loss_gdp=p[28],
                   penalty=p[29], capacity=p[31], revolution=p[49])


def audit(data, following=None, months=0, annual=12 * B):
    players = majors(data)
    if following is not None:
        later = majors(following)
        require(following[5][0] == data[5][0] + 1 and following[3] == data[3]
                and following[27] == data[27] and players.keys() == later.keys())
        require(all(later[k][2] == v[2] for k, v in players.items()))
    rows = []
    for key, p in players.items():
        x = from_record(p, annual)
        current = effective(x.raw_growth, x.capacity, x.loss_gdp)
        result = dict(main=p[2], wealth=x.wealth, capacity=x.capacity,
                      transport_factor=capacity_factor(x.capacity, x.loss_income),
                      previous_growth=p[18], implied_growth=current,
                      lag_gap_pp=(p[18] - current) * 100, tech=x.tech, training=x.training,
                      transport=x.transport, loss_income=x.loss_income, loss_gdp=x.loss_gdp)
        if following is not None:
            q = later[key]
            result.update(cash_change=q[7]-x.cash, next_growth_error_pp=(q[18]-current)*100,
                          wealth_change=q[14]-x.wealth, capacity_change=q[31]-x.capacity)
        if months:
            trial = run(x, months, "peace")
            result.update(illustrative_only=summary(trial))
            if following is not None:
                result["unexplained_vs_example"] = q[7] - trial[0]["cash"]
        rows.append(result)
    human = next(r for r in rows if r["main"])
    peers = [r["wealth"] for r in rows if not r["main"]]
    return dict(schema=data[1], turn=data[5][0], majors=len(rows), peer_wealth=[min(peers), max(peers)],
                human_wealth_factor=1 + human["wealth"],
                max_abs_lag_gap_pp=max(abs(r["lag_gap_pp"]) for r in rows),
                note="Lag gap compares different months. Runs assume common annual and example costs.",
                records=rows)


def read(path, excluded):
    require(0 < path.stat().st_size <= LIMIT)
    raw = path.read_bytes()
    return decode(raw), sha256(raw).hexdigest() in excluded


def audit_files(path, following=None, months=0, annual=12 * B, registry=None):
    """Recognize identical copies locally without assuming every other save is clean."""
    if registry is None:
        registry = Path(__file__).resolve().parents[1] / "local" / "excluded-saves.txt"
    excluded = set(registry.read_text(encoding="utf-8-sig").lower().split()) if registry.is_file() else set()
    initial, affected = read(path, excluded)
    later, affected_next = read(following, excluded) if following else (None, False)
    report = audit(initial, later, months, annual)
    if affected or affected_next:
        report.update(provenance="cheat-affected", use="Exclude all nations and outcomes from balance evidence.")
    else:
        report.update(provenance="unverified", use="Confirm clean campaign history before interpreting values.")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save", type=Path)
    parser.add_argument("--next", type=Path, help="one turn later from the same campaign")
    parser.add_argument("--months", default=0, type=int, help="illustrative peace run per major")
    parser.add_argument("--annual", default=12., type=float, help="assumed annual income per major in billions")
    args = parser.parse_args()
    if not 0 <= args.months <= 360 or not 1 <= args.annual <= 1000:
        parser.error("months 0..360, annual 1..1000")
    print(json.dumps(audit_files(args.save, args.next, args.months, args.annual * B),
                     indent=2, allow_nan=False))
