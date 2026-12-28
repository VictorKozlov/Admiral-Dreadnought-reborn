"""Build a standalone budget exercise and its matched trial audit.

python -B scripts/budget_advice.py --out reports/italy-budget
"""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campaign import budget_advice
from campaign.config import check


TEMPLATE = Path(__file__).with_suffix(".html")
MARKER = "/*BUDGET_DATA*/"


def render(trials):
    template = TEMPLATE.read_text(encoding="utf-8")
    check(template.count(MARKER) == 1, "Unexpected budget exercise template")
    # The live challenge needs neither the paired paths nor their future outcomes.
    summary = {k: trials[k] for k in ("scenarios", "opportunities", "coverage", "alerts", "policies")}
    data = dict(**budget_advice.exercise(), trial=summary)
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    return template.replace(MARKER, payload)


def export(folder):
    folder = Path(folder)
    trials = budget_advice.run()
    html = render(trials)
    audit = json.dumps(trials, indent=2, allow_nan=False) + "\n"
    folder.mkdir(parents=True, exist_ok=False)
    for name, body in (("Admiral-Budget.html", html), ("trials.json", audit)):
        with (folder / name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(body)
        check((folder / name).read_text(encoding="utf-8") == body, "Could not verify " + name)
    return folder / "Admiral-Budget.html"


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="A new report directory")
    args = parser.parse_args()
    try:
        print(export(args.out))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
