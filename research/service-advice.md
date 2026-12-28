# How much shipping should Italy buy in March?

[DES-09](http://127.0.0.1:8774/#DES-09) · [Advisor](../campaign/service_advice.py) · [Province simulator](province-campaign.md) · Conditional simulation on build 20510515

**In the 1920 Normal example, +26 restores full service at the current estimate. +28 also covers both listed stress cases.** The extra two points cost $8,225,856 in March at the current estimate and leave $6,436,864 less by July. Under the higher development assumption they avoid three direct bills and leave $1,466,122,240 more. The simulation provides no probabilities for these cases. No order changes until a choice is explicitly made.

## The tradeoff in game dollars

Start with January's opening conditions. Hold transport neutral in January and cut it by 0.25 in February. March starts with $6,080,935,936 and 99.04147% service. Leave the requested +25 visible. Compare all 201 settings from −100 through +100 in steps of one. A setting of +25 means a signed transport control of +0.25. It does not promise a 25 percentage point increase in capacity.

Hold research at 50%, training at 25% and March's modeled fleet groups at $479,152,628, including $427,108,704 of construction. For each March choice, keep the following three signed controls at zero. Zero still carries an ordinary renewal fee. The table uses the current estimate.

| March setting | March shipping fee | April capacity | April cash | Direct bills in April–June | July cash |
|---|---:|---:|---:|---:|---:|
| −100, most cash immediately | $0 | 95.21540% | $8,271,930,368 | $511,992,704 | $12,418,379,776 |
| 0, neutral | $411,293,568 | 99.04147% | $7,860,636,672 | $512,134,176 | $12,034,042,880 |
| +25, requested | $514,116,960 | 99.99799% | $7,757,813,248 | $512,169,552 | $11,937,959,936 |
| +26, covers estimate | $518,229,888 | 100.03625% | $7,753,700,352 | $0 | $13,257,629,696 |
| +28, covers wide set | $526,455,744 | 100.11277% | $7,745,474,560 | $0 | $13,251,192,832 |

At +25, the rounded display could read 100.00%. The unrounded capacity is 0.9999799132347107. The first direct charge is $169,338,688 in April. At +26 the opening estimate for the March fee is $514,396,032 and the simulated payment after regional growth is $518,229,888. The model updates the stores once, so only one fee reaches cash.

The March order changes the ordinary fee immediately. Its first cash and capacity differences appear at April's opening. The first different allocation and any new shortage bill occur during April. Four-month research and training together rise from $4,067,750,768 at +25 to $4,379,257,216 at +26. These amounts describe expenditure. They do not establish an unlock or level of readiness.

### How uncertainty changes the minimum

Every set includes the current estimate. A stress case replaces development immediately before this decision and carries the supplied values through the following months. It preserves all earlier cash, regional and national growth, population and service stocks. Wide applies 90% and 110% of each initial table value. Near applies 98% and 102%. Mixed alternates 110% and 90% across the sorted identities, then reverses the assignment. These declared cases are neither random samples nor a bound on other draws.

| March scenario | Current minimum | Minimum for near or mixed | Minimum for wide | Current cost of covering wide instead |
|---|---:|---:|---:|---:|
| 1890 Normal | +25 | +25 | +25 | $0 |
| 1920 Normal | +26 | +26 | +28 | $8,225,856 |
| 1920 Hard | +26 | +26 | +28 | $8,224,864 |

The two 1920 opening profiles have different bills, crew requirements and national inputs. AI income scaling is excluded from the player's calculation. The rows cannot identify a causal difficulty effect. In the high 1920 Normal case even +27 reaches only 99.98493%. Buying +28 instead of +26 costs $8,969,088 more in that case and avoids $560,754,848 in direct bills. The rest of the cash difference includes changed allocations, renewal fees, expenses and rounding.

The worst service case need not have the lowest closing balance. At +25, high development gives the least capacity, low development the least immediate cash, and the current estimate the least July cash. The advisor keeps those case identities separate.

## Funding and failure

Full service requires an unrounded capacity of at least one immediately after the decision's investment. The reserve test independently requires **all four post-payment balances** to meet or exceed a user-specified amount. The default is zero. An opening shortfall is shown separately. A reserve changes no expense, credit or choice. For 1920 Normal with the wide set, a reserve of $7,457,579,008 admits +28. Raising the reserve by $1 leaves no fully covered and funded setting. The physical minimum stays at +28.

| January edge case | Current minimum | Wide minimum | Interpretation |
|---|---:|---:|---|
| `infeasible` | None | None | At 62% service even +100 reaches only 66.78491% under the current estimate |
| `underfunded` | 0 | 0 | Zero cash and $7 billion construction per month leave every choice unfunded |
| `full` | 0 | 0 | Exactly 100% qualifies |
| `one_below` | +1 | +1 | The previous binary32 value below 100% fails despite display rounding |
| `surplus` | −26 | −23 | At 101% the smallest qualifying signed setting is a cut. Keeping zero remains available |

The cash comparison maximizes the first closing balance at the current estimate. The other comparisons minimize the signed setting under the stated constraints. Ties use the lowest permitted setting. No comparison silently takes an unaffordable action, alters fleet commitments or injects cash.

## Run, inspect and undo

~~~powershell
python -B -m campaign.service_advice
python -B -m campaign.service_advice --year 1890 --stress mixed
python -B -m campaign.service_advice --difficulty hard --reserve 7000000000 --all-actions
python -B -m campaign.service_advice --detail 26 --case high
python -B -m campaign.service_advice --edge one_below
python -B -m unittest tests.test_service_advice
~~~

The default summary keeps only distinct comparison settings after the full sweep. `--all-actions` returns every action. Use `--inputs-only` to inspect a decision packet or pass a complete packet as a positional JSON file. An input contains only an opening, past actions, a pending request and named assumptions. The declared decision must be the last month of that prefix. Future orders, undeclared reset entries and incoming balances are rejected. The four departures must finish before year rollover.

If the scenario already schedules a reset for the decision month, the current estimate includes it. The detailed current path retains the simulator's full reset record, including the earlier quote for the candidate order and its change after the reset. An unchanged multiplier map still records the reset with zero changed provinces.

~~~python
from campaign import service_advice as advisor

packet = advisor.example(1920, "normal", stress="wide")
offer = advisor.preview(packet)
print(offer["choices"])
trial = advisor.detail(packet, 28, "high")
print(trial["first_difference_from_request"])
edit = advisor.choose(packet, 28)
assert advisor.undo(edit) == packet
~~~

For another decision use `advisor.decision(scenario, departure, settings=[0, 25, 27, 30])` with a [RULE-10](../campaign/province_campaign.py) scenario ending at that departure. The sorted unique integer settings must include the pending request. The advisor evaluates only those settings. A missing minimum is returned as JSON null. Choosing returns an editable local copy, and undo checks the receipt before restoring the original pending value. Neither call writes to disk or sends a command to the game.

### Schema 1 for a local interface

`advisor.board(year=1920, difficulty="normal", stress="wide", reserve=0)` returns the same data as a full preview. `actions` is ordered by signed setting. Each action's `results` is keyed by declared case ID. In addition to the table fields, `total_research`, `total_training`, `total_budget` and `total_fee` sum four payments. `cash_change` is last cash minus opening cash. `bill` is the current direct charge and `bills` sums the following three. The earliest charge and reserve failure use departure dates, while `first_short_close` records the associated arrival. `worst_case` identifies the case producing each adverse value, using declaration order for ties. `insurance` compares the two physical minima under identical conditions and remains null when either is unavailable.

The menu is synthetic. The human control's attainable spacing is unverified. The underlying [province model's limits](province-campaign.md) apply, including fixed fleet commitments, peacetime, no battle damage, no forced spending changes and no inferred response from players. No holdout, timing or verified-game claim is made.
