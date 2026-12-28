# WORLD-02 · Ports, trade access and bilateral payments

The eight-month [fixture](../examples/world-routes.json) asks two questions. Does
capturing a province with two ports count its production twice? Does lifting a
local restriction restore trade while the other nation is still blockaded?
The answer is **no to both** under these declared rules. All figures below are
generated from explicit synthetic inputs. They do not measure stock behavior.

## Run and inspect

Run from the repository root with fresh output directories.

```powershell
python -B -m unittest discover -s tests -p test_world_routes.py
python -B -m campaign examples/world-routes.json --out reports/routes-full
python -B -m campaign examples/world-routes.json --until 3 --out reports/routes-prefix
python -B -m campaign examples/world-routes.json --resume reports/routes-prefix/reference-checkpoint.json --out reports/routes-tail
```

Read the normal ledger in `reference.csv` alongside the array of country-month
receipts in `reference-routes.json`, joined by `month` and `nation`. Append the
tail to the prefix when comparing with the full run. Each arm in `manifest.json`
includes `config.routes`, the final `routes` state and the digest of that arm's
route receipts. The resume input is the full `reference-checkpoint.json`.

## Fixed controls and results

Three powers start at $12 billion annual income each, with equal cash, army,
policies, full capacity and zero transport investment. Raw monthly growth of
−0.0017 offsets the full-capacity contribution. Neutral owns no declared ports
and receives no events. Its ledger is unchanged against the run without routes.
All amounts in the two annual columns are billions of dollars per year.

| Month | Opening change | North | South | Active trade credited globally |
|---|---|---:|---:|---:|
| 1 | Full access already included | 12.00 | 12.00 | $540 million |
| 2 | South takes Headland and both ports | 10.44 | 13.02 | $0 |
| 3 | North recovers Headland. Local interdiction and South's national blockade start | 11.64 | 11.82 | $0 |
| 4 | Local restriction lifted. National blockade continues | 11.64 | 11.82 | $0 |
| 5 | National blockade expires | 12.00 | 12.00 | $540 million |
| 6–8 | No further change of access or ownership | 12.00 | 12.00 | $540 million |

Month 2 moves one $1.2 billion provincial income stream between powers.
North loses another $360 million of directed trade. South loses $180 million of
exports, so its net annual increase is $1.02 billion. The three powers together
lose $540 million, exactly the suspended trade. Production over the two
declared provinces stays at $2.2 billion throughout. Restoration recovers the
province once. Only month 5 brings back the trade.

In month 6 North sends $1,200,000.01 in assistance and South sends $800,000
in reparations. North closes $400,000.01 below the otherwise identical
no-payment control, South the same amount above. Month 7's two $300,000
payments cancel in aggregate. Both IDs must still appear once per party.
The month 6 balance difference persists through month 8 with these fixed
policies. The budget and expense rows match the no-payment control.

## Input and ordering contract

The optional scenario object `routes` has `version: 1`, a nonempty `provinces`
array, `links`, `changes` and optional `transfers` labels. Only scenarios with
explicit `nations` qualify. Geography, directives and regular events use distinct
identifiers. Supply positive dollar values with whole-cent precision.

* A province has an `id`, a single opening `owner`, an `annual` value and a
  `ports` array. Ports move together and cannot belong to two provinces.
* A link has an `id`, `from` port, `to` port and `annual` value. The original
  exporter's annual account includes that value at full access. Enter a separate
  reverse link for the other side. Domestic and duplicate directed links fail.
  Provincial and full-access trade claims must fit the declared opening annual
  input of each power.
* A change has an `id`, integer `month` and `kind`. A `capture` names a
  `province` and gaining `nation`. A `restore` returns that province to its
  opening owner. A `block` or `lift` names one `link`. Opposing orders on
  one object in one month, repeat seizures, lifting an open link and premature
  restorations are rejected.
* Regular `events` remain the sole payment and national blockade schedule.
  `routes.transfers` may label a transfer ID `allied` or `reparations`.
  Labels do not impose a diplomatic rule or create a second payment.

Opening membership is applied first. All independent directives take effect at
the same opening, before testing access. A link pays only if both original
parties are active, both ports retain their original owners and neither a local
block nor a national blockade of either endpoint applies. All blocking reasons
remain visible together. A regular blockade lasts from its scheduled month up
to, and excluding, start plus duration. Overlapping blockades require all
applicable restrictions to expire. A regular national blockade also retains its
usual effect on state income. A local block changes only its link.

The annual account at a boundary equals the sum of owned provincial values and
open outgoing trade. `prepare` adds **the change** in this account to the
engine's carried annual input, once. `next_annual` remains the ordinary engine
carry before the next opening's directives. With organic growth enabled, gains
or losses accumulated during occupation persist after the fixed principal
returns. An adjusted annual input below one cent aborts the calculation.

`first_changed_term` compares the month's direct inputs with continuing the
previous ownership, access and national blockade flags and omitting this month's
payments. The first nonzero net annual change takes precedence, then a changed
national `blockade` flag, then a nonzero net `transfer`. Null means no change
on those terms. Inspect `ownership`, `routes`, `blockade_ids`, `event_ids`
and `transfers` for offsetting or overlapping causes. This comparison holds
other engine inputs fixed and makes no claim about long-run policy responses.

## Integrity and scope

[The route module](../campaign/world_routes.py) stores accounts and signed
payment legs in integer cents. It checks each scheduled ID and both parties
before settlement. The usual `engine.step` posts the transfer after computing
ordinary net revenue. `finish` verifies event IDs, opening inputs, net revenue,
the signed transfer, closing cash and the engine carry, then returns the same
world. It rejects a movement differing by half a cent or more, including loss
of precision in an unusually large floating-point balance. Exact integer
transfer legs must sum to zero. Annual trade income has no such conservation
rule when access changes.

With [lifecycle rules](lifecycle.md), membership at the start of settlement
controls eligibility. Inactive parties' accounts freeze, their links close,
and regular payments involving them are skipped as a pair. Earlier postings
remain in the checkpoint. The route state records first absence and the set
that actually settled, which can differ from the survivors at the close.
Re-entry and transfer of territory involving an inactive power are unsupported.
Checkpoint validation reconstructs the route accounts and event history from
the script and declared absence boundaries. It cannot authenticate the history
of an arbitrary externally rewritten world.

The [tests](../tests/test_world_routes.py) use synthetic data, including
simultaneous captures, zero-net payments, forged and missing receipts, overlapping
restrictions, organic growth, war and inactive parties. There is no installed
geography, estimated stock trade law, automatic alliance, seizure algorithm,
battle outcome or affordability condition. These are controlled experiments
for comparing mechanisms. No live save or held-out campaign is used.
