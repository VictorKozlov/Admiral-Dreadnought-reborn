# How diplomatic tension changes the army bill

[ECO-12](http://127.0.0.1:8774/#ECO-12) · build 20510515 · single-month calculation · Italy 1890 calibration

**One active relationship at −60 or worse doubles the peacetime starting rate from 1.5% to 3%.** Exactly −100 represents war and is excluded from this test. A separate tense relationship still counts. One qualifying pair suffices, and multiple pairs do not stack. Both governments in the pair can face a higher army bill even before a war starts. The rate is an input to mobilization.

## What the program checks

In the pinned Windows build, `Player.ConscriptionPencentage()` at GameAssembly RVA `0x6b20f0` (metadata token `0x06000c78`) reads `CampaignController.Data.Relations.Values`. The LINQ calls at relative offsets `+0x18e`, `+0x1cb` and `+0x1da` filter the relations, select the other endpoint and ask whether any remain. The delegate metadata references at `+0x16f` and `+0x1ac` resolve to the two lambdas below. No country names, cash movements or event answers enter this selection.

| Check | Evidence in the pinned build |
|---|---|
| Player is either endpoint | `Player.<AtTension>b__259_0`, token `0x06000ce4`, RVA `0x6c24c0`, calls `Relation.AnyOnePlayerIs` at `0x1fc6660`. This compares each side's `BaseData.Id`. |
| Attitude ≤ −60 and unequal to −100 | `Relation.HighTension`, token `0x06000d19`, RVA `0x1fc6be0`, compares the float at `+0x20` with both constants. `Relation.get_isWar` tests equality to −100. |
| Both endpoints enabled | `Relation.IsDisabled` at `0x2c1370` checks both runtime player flags at `+0x1c`. The predicate negates this test. |
| Other endpoint | `Player.<AtTensionWith>b__262_0`, token `0x06000ce6`, RVA `0x6c2430`, delegates to `Relation.PlayerBesides`. |
| Rate | `+0x1eb` (491 decimal) jumps to the low branch when the result is false. The multipliers are 0.03 at `+0x2b8` and 0.015 at `+0x38d`. |

Use [the metadata reader](../tools/inspect_build.py) to locate the symbols. Native offsets above are relative to this build, independent of the load address. A name listing alone cannot verify the comparisons.

**Check the save fields.** Schema 53 stores the 60-element player rows under index 6 and 12-element relation rows under 15. Both reserve field zero. Relations use slots 1 and 2 for endpoints, 3 for attitude, 4 for alliance and 11 for distance. Alliance and distance are separate flags. Players use slot 50 for disabled, 53 and 54 for war dates, 55 for residual mobilization and 59 for the army funding percentage. Runtime offsets measure bytes and differ from the serialized indices. Row order and endpoint order have no effect. The decoder matches names after requiring unique records and unique unordered pairs. It rejects incomplete coverage among active majors. Other active endpoints still qualify. No output contains private names, save identifiers or record keys.

## What changed in the calibration

Each monthly cut had ten major powers and all 45 unordered diplomatic pairs. The first state is the opening, followed by five first arrivals before decisions. The separate May reload and June post-answer copy had the same tension pairs and values as their corresponding arrivals. The observations belong to one clean campaign.

| 1890 | Japan and China | Russia and Austria-Hungary | Majors at 3% | China's saved army funding | China's repriced bill / state |
|---|---:|---:|---:|---:|---:|
| January | — | — | 0 / 10 | 100% | 21.82% |
| February | — | — | 0 / 10 | 100% | 21.17% |
| March | −63.562 | — | 2 / 10 | 100% | 42.37% |
| April | −63.516 | — | 2 / 10 | 90% | 37.82% |
| May | −73.451 | −61 | 4 / 10 | 80% | 32.91% |
| June | −73.255 | −61 | 4 / 10 | 90% | 36.72% |

A dash means the pair did not qualify. In March, the 3% branch puts China's fresh quote above the adjustment threshold. Funding then falls in April and May. The May quote drops below that threshold and the June save shows an increase. This sequence agrees with the sign of the inferred adjustment. Exact in-turn timing remains unverified.

### Independent June repricing

The table holds each nation's current funding, territory, population and estimated state budget fixed and varies the starting rate only. Values are annual millions of game dollars, rounded independently. The calculation uses the installed development table and current provincial, national, oil, government, capacity and allied inputs. It excludes any estimate derived from an observed payment.

| Nation | Funding | At 1.5% | At 3% | Selected by relations |
|---|---:|---:|---:|---:|
| Austria-Hungary | 100% | 1,050.80 | 2,101.61 | 2,101.61 |
| China | 90% | 2,825.29 | 5,650.58 | 5,650.58 |
| Japan | 100% | 847.55 | 1,695.10 | 1,695.10 |
| Russia | 100% | 1,954.10 | 3,908.20 | 3,908.20 |
| Italy | 100% | 973.24 | 1,946.47 | 973.24 |
| Spain | 100% | 638.88 | 1,277.76 | 638.88 |

Across the four affected powers the fresh annual estimate rises by **$6,677,747,889** versus setting every power to 1.5%. This is a conditional difference in annual army expenses. The monthly naval allocation also depends on projected state income and the naval share. A national treasury does not pay this entire difference in June.

### Cross-check using the earlier funding

`Player.YearlyArmyBudget` at `0x6c2a00` caches the bill by turn. The [ECO-11 inputs](../examples/italy-relief.json) use the prior funding fraction, prior national growth stock and capacity, and reconstructed provincial income. Applying those factors to the same rate choice reproduced both annual army estimates from [the relief calculation](../campaign/relief.py) to the cent in all four cases. The calculations share the army formula. This checks consistency between implementations and cannot validate the cache timestamp.

| Nation | Earlier funding | Selected annual army bill | Monthly allocation at 1.5% | Monthly allocation at 3% |
|---|---:|---:|---:|---:|
| Italy | 100% | $977,139,221 | $86,148,714 | $81,464,308 |
| Russia | 100% | $3,906,237,421 | $98,745,076 | $85,724,285 |
| Spain | 100% | $638,324,909 | $55,994,087 | $53,083,964 |
| China | 80% | $5,024,500,881 | $93,587,557 | $77,006,704 |

China illustrates the timing problem. Substituting 90% in place of 80% would raise the underlying bill by 12.5% with all other inputs fixed. An emergency grant is a later transaction priced from the allocation. Neither the grant nor its inferred size selects the tension branch.

## One-month rules and limits

- [The calculator](../campaign/conscription.py) calls [`national.army_bill`](../campaign/national.py) for both rates and applies the existing annual cap of 55% of the state budget. The funding fraction scales the army separately. A saved percentage of zero initializes to 100.
- `Player.ReduceConscriptionArmyBudget` at `0x6c0000` subtracts ten percentage points if the annual army bill exceeds 33% of state, otherwise it adds ten. The range is 25–100%. The diagnostic reports the conditional result if repriced now. It does not advance the month or alter the naval spending controls.
- Enter `war_turns` explicitly. The rate interpolates toward 11.5% as `war_turns × military_gov / 60` rises from zero to one. `Player.TurnsInWar` at `0x6c1fd0` uses zero before war, elapsed turns while at war, and the completed duration times residual mobilization divided by 100, truncated, after war. Active war separately removes the large-population reduction above 200 million home residents. The calculator corrects that factor for war entry at zero elapsed turns and peacetime demobilization.
- The threshold comparison uses single precision. Most underlying bill arithmetic uses the shared Python model. The calibration covers peace only. No holdout, campaign forecast, exact cache replay or change to the reference simulator is included.

## Reproduction

Run `python -B -m unittest discover -s tests -p test_conscription.py` from the checkout. The tests use generated rows. For a decoded, trusted monthly copy, `peace_rate(save, name)` returns the starting rate. `diplomacy(save, name)` also returns counts under `active_relations`, `high_tension_relations` and `war_relations`. Check `war_relations` separately when a comparison requires peace. `price(save, name, home_population=home, population=total, state=annual_state, military_gov=modifier, war_turns=elapsed)` returns both estimates. Supply `army_fraction` only to test another funding fraction.

To reproduce the private calibration cuts use the existing registered Italy folder and the checked installed tables. Run this Python snippet in the project environment with `GAME` set to the install directory. It prints anonymous aggregates only. The registration confirms the opening. Use only witnessed, detached descendants of that opening.

```python
import os
from hashlib import sha256
from pathlib import Path
from campaign import conscription, installed, snapshot
from tools import playtest, save_summary

folder = Path("local/study/it1890a")
_, stock = installed.load(Path(os.environ["GAME"]))
tables = snapshot.attach(stock, folder)
assert tables.captured["receipt"]["split"] == "calibration"
excluded = snapshot.REGISTRY.read_text(encoding="utf-8-sig").lower().split()
for month in range(1, 7):
    path = folder / ("opening.bin" if month == 1 else f"after-{month-1:03}.bin")
    playtest.plain(path)
    with path.open("rb") as stream:
        raw = stream.read(save_summary.LIMIT + 1)
    assert 0 < len(raw) <= save_summary.LIMIT and sha256(raw).hexdigest() not in excluded
    print(conscription.calibration(snapshot.unpack(raw), tables, month))
```
