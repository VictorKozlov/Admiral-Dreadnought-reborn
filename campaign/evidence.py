"""Check a local Steam build read-only. No game code is loaded."""
from hashlib import sha256
from pathlib import Path
import re
from economy.model import Parameters, DEFAULTS
from tools.inspect_build import numeric_params, text_assets

BUILD = 20510515
BINARY = "bd1bd5dc13318348d13de10cdb6b80dd0322e55acce88447c92bd7252262acc8"
METADATA = "e98209daf62b59ec0545784f6a0a5c216499bbb8c6a9a17d19becb6d9a98bd7f"
ORIGINS = {
    "naval_budget_percent": ("NavalBudgetPercent", "percentage points"),
    "budget_mod_mult": ("NavalBudgetPercent", "per modifier point"),
    "war_naval_budget_mult": ("NavalBudgetPercent", "multiplier"),
    "blockade_income_modifier": ("StateBudget", "fraction removed"),
    "tr_capacity_bonus": ("StateBudget", "per unit above full capacity"),
    "revol_gdp_multiplier": ("StateBudget", "fraction added during revolution"),
    "tr_capacity_cost": ("ExpensesTransportCapacity", "coefficient on annual income"),
    "transport_capacity_factor": ("NextTurn", "capacity investment coefficient"),
    "war_wealth_growth_add": ("DesiredWealthGrowth", "monthly growth adjustment")
}
COVERAGE = {
    "inferred": ["state and naval budget", "monthly charges", "capacity investment"],
    "supplied": ["opening national income", "annual army bill", "active fleet and yard charges",
                 "political modifiers", "war and blockade schedule", "construction quotes"],
    "estimated": ["growth target and loss decay", "order admission and delivery timing",
                  "event sequence and transfers"],
    "absent": ["territorial production", "strategic AI", "battles", "technical unlocks",
               "political decisions", "historical victory conditions"]
}


def fingerprint(path):
    digest = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_parameters(raw):
    header = "|".join(map(re.escape, ORIGINS))
    values = {}
    for name, value in numeric_params(raw, "^("+header+")$"):
        if name in values:
            raise ValueError("Duplicate parameter "+name)
        values[name] = value
    for name, value in vars(DEFAULTS).items():
        if name not in values or values[name] != value:
            raise ValueError(f"Missing or changed parameter {name} for build {BUILD}")
    # Keep the JSON representation identical between checked and pinned starts.
    return Parameters(**{k:type(vars(DEFAULTS)[k])(v) for k,v in values.items()})


def verify_build(game):
    game = Path(game)
    data = game/"Ultimate Admiral Dreadnoughts_Data"
    for file, expected in [(game/"GameAssembly.dll", BINARY),
                           (data/"il2cpp_data/Metadata/global-metadata.dat", METADATA)]:
        if fingerprint(file) != expected:
            raise ValueError(f"{file.name} differs from the reference build")
    return data


def verify(game=None):
    if not game:
        return DEFAULTS, "offline pinned values"
    data = verify_build(game)
    blocks = [f.read(n) for _, n, f in text_assets(data/"resources.assets", re.compile("^params$", re.I))]
    if len(blocks) != 1:
        raise ValueError("Expected one params TextAsset")
    return parse_parameters(blocks[0]), "local binary, metadata and nine numeric parameters checked"
