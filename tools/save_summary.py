"""Read local UAD snapshots. Aggregate fields only, never write a game file."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

LIMIT = 128 * 1024**2
MODES = {0: "Slow", 1: "Mixed", 2: "Fast"}
DIFFICULTIES = {0: "Normal", 1: "Hard", 2: "Legendary", 3: "Easy"}
STATUS = ("None", "Normal", "Building", "InSea", "Repairing", "Sunk", "Scrapped",
          "Erased", "Mothballed", "LowCrew", "Refit", "Commissioning")


def decode(raw):
    import lz4.block
    import msgpack
    # MessagePack-CSharp Lz4Block, ext32 / type 99 / int32 decoded size.
    if len(raw) < 12 or raw[0] != 0xc9 or raw[5:7] != b"\x63\xd2":
        raise ValueError("Expected MessagePack LZ4 block")
    size = int.from_bytes(raw[7:11], "big", signed=True)
    if int.from_bytes(raw[1:5], "big") != len(raw) - 6 or not 0 < size <= LIMIT:
        raise ValueError("Invalid compressed or uncompressed size")
    data = lz4.block.decompress(raw[11:], uncompressed_size=size)
    if len(data) != size:
        raise ValueError("Truncated block")
    return msgpack.unpackb(data, raw=True, strict_map_key=False, object_pairs_hook=list,
                           max_array_len=500_000, max_map_len=500_000,
                           max_bin_len=LIMIT, max_str_len=LIMIT, max_ext_len=LIMIT)


def require(condition):
    if not condition:
        raise ValueError("Unsupported campaign layout")


def summary(save):
    require(isinstance(save, list) and len(save) in (34, 35))
    require((save[1], len(save)) in ((46, 34), (53, 35)))
    require(isinstance(save[5], list) and len(save[5]) == 1 and type(save[5][0]) is int)
    require(all(isinstance(save[k], list) for k in (6, 9, 12, 13, 14, 22)))
    out = {"schema": save[1], "turn_index": save[5][0],
           "ship_records": len(save[13]), "sub_records": len(save[14]),
           "moving_groups": len(save[22])}
    if save[1] == 46:
        out["note"] = "Older layout. Top-level counts only. Load compatibility unknown."
        return out
    require(save[27] in DIFFICULTIES and save[34] in MODES)
    ships = save[13]
    require(all(isinstance(r, list) and len(r) == 92 and type(r[66]) is int
                and 0 <= r[66] < len(STATUS) for r in ships))
    require(all(isinstance(p, list) and len(p) == 60 and type(p[4]) is bool
                for p in save[6]))
    major = [p for p in save[6] if p[4]]
    require(all(type(p[i]) in (float, int) and math.isfinite(p[i])
                for p in major for i in (15, 17, 18, 27, 28, 31)))
    out.update(difficulty=DIFFICULTIES[save[27]], designs=MODES[save[34]],
               province_records=len(save[9]), port_records=len(save[12]),
               ship_status=dict(Counter(STATUS[r[66]] for r in ships)),
               major_records=len(major),
               zero_inflation=sum(p[17] == 0 for p in major),
               zero_loss_fields=sum(p[27] == p[28] == 0 for p in major))
    if major:
        out["capacity_pct_range"] = [round(op(p[31] for p in major) * 100, 2)
                                     for op in (min, max)]
        # One field is explicitly previous-turn state. This is a comparison, not a formula.
        out["previous_effective_minus_current_growth_pp_range"] = [
            round(op(p[18] - p[15] for p in major) * 100, 6) for op in (min, max)]
    return out


def main():
    if __package__:
        from .analyze_turns import PROFILE
    else:
        from analyze_turns import PROFILE
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("files", type=Path, nargs="*")
    args = cli.parse_args()
    paths = args.files or sorted(PROFILE.glob("save_*.bin"))
    if not paths:
        cli.error("No save files found")
    bad = False
    for path in paths:
        try:
            if path.stat().st_size > LIMIT:
                raise ValueError("File too large")
            out = summary(decode(path.read_bytes()))
            print(path.name, json.dumps(out, indent=2))
        except ImportError:
            cli.error("Install requirements.txt in a local Python environment for save inspection.")
        except Exception as exc:
            # A single incompatible slot must not conceal the remaining results.
            bad = True
            print(path.name, "Skipped unreadable or unrecognized save", type(exc).__name__)
    return int(bad)


if __name__ == "__main__":
    raise SystemExit(main())
