"""Bundle the reference scenarios into a portable local report with no server dependency."""
from argparse import ArgumentParser
import json
from pathlib import Path

from .model import EXPERIMENTS, SCENARIOS, Inputs, run, summary


WEB = Path(__file__).resolve().parents[1] / "docs" / "board"


def examples():
    for scenario in SCENARIOS:
        sample = {}
        for policy in ("reference", *EXPERIMENTS, "bonus"):
            x = Inputs(wealth=.05) if policy in ("bonus", "neutral") else Inputs()
            rows = run(x, 60, scenario, "reference" if policy == "bonus" else policy)
            sample[policy] = dict(rows=rows, summary=summary(rows))
        yield scenario, sample


def render():
    html = (WEB / "economy.html").read_text(encoding="utf-8")
    css = (WEB / "lab.css").read_text(encoding="utf-8")
    js = (WEB / "lab.js").read_text(encoding="utf-8")
    data = json.dumps(dict(examples()), allow_nan=False, separators=(",", ":"))
    html = html.replace('<link rel="stylesheet" href="/lab.css">', "<style>"+css+"</style>")
    html = html.replace('<script defer src="/lab.js"></script>', "")
    html = html.replace("<body>", '<body class="portable">')
    html = html.replace('href="/economy"', 'href="#options"').replace(
        'href="/reference/Economy"', 'href="http://127.0.0.1:8774/economy"')
    html = html.replace('Equations &amp; evidence ↗', 'Open adjustable lab ↗')
    html = html.replace("Campaign board</a>", "Local board</a>")
    html = html.replace('href="/', 'href="http://127.0.0.1:8774/')
    html = html.replace("Independent of live play", "Offline · five years")
    html = html.replace("See the clean campaign task ↗", "Clean campaign task on local board ↗")
    html = html.replace("No game files are changed.", "Start Board.cmd for the local board and adjustable inputs.")
    return html.replace("</body>", "<script>window.campaignExamples="+data+";</script>\n"
                        "<script>"+js+"</script></body>")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="new .html file to create")
    path = parser.parse_args().file
    if path.suffix.lower() != ".html":
        parser.error("Choose an .html file")
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(render())
