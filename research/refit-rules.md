# How the AI chooses a refit

[SIM-08](http://127.0.0.1:8774/#SIM-08) models the decisions of one AI major in one campaign month. Use [the emulator](../campaign/refit_ai.py) before running a private stress experiment. It has no game connection, file access, random generator or clock. Its results are conditional decisions. They cannot establish real elapsed time or successful construction.

## Evidence and inputs

Static inspection of Steam build 20510515 covered `CampaignController.<AiRefitShips>d__190.MoveNext`, its three captured predicates and year selector, the corresponding `NextTurn` call site, `Ship.<GenerateRandomShip>d__573`, `Ship.RefitCostPerMonth` and `PlayerController.RefitShipsStart`. The installed parameters give `ai_refit_base = 0.5`, `ai_refit_simple = 0.7`, `refit_simple_mult = 0.05` and `refit_cost_mult = 1`. The executable has other fallback values when the table is missing.

Call `evaluate(nation, draws, stress=False, force=False, force_simple=True)`. Supply the original orders of `Player.designs` and `Player.fleet` as tuples of `Design` and `Hull`. Preserve case in names and use the exact status `Normal`. Use `creation_year(start_year, turn)` to convert a signed creation turn to its calendar year. The game adds that many months to January 1 of the campaign start. Supply the actual refit phase turn, after the date advance. Player IDs come from game data. List positions alone do not establish them.

Use `None` for unavailable values, including unknown battle delays, prices and decision draws. The default empty refit name means no linked refit. The default false controller flag means a fresh phase. For several ordinary AI players in the same phase pass the previous result's `ai_refit_ship_after` in sequence. Missing inputs can leave that flag unknown.

## Decision order

1. The initial draw is in percent. Below 50 passes. Ordinary `force` bypasses only this test. The game still consumes its draw.
2. Compare `CashAndIncome(false)` against `Revenue() × aiRefit × funds_ratio`, including equality. In this build `Revenue()` calls `Budget()` and available funds equal `cash + (Budget() − Expenses())`. The supplied random multiplier lies in [0.6, 1]. Passing sets a controller flag. Failure leaves its previous value alone. A true flag admits the calendar check.
3. Require `turn % major_count == player_id`. The controller clears the shared flag once before visiting AI players. Synthetic `stress=True` admits the nation through chance, the initial finance gate and calendar only. It leaves the shared flag untouched. Selection and affordability still apply.
4. Begin at the oldest design creation year. A refit design must also have a positive year parsed from its parenthesized name strictly earlier than the selected year. Choose among that year's qualifying designs. An empty pool clears the choice and leaves the year unchanged. A chosen design with no preliminary matching ship advances the year. Stop on a match or after five trials.
5. A preliminary match requires a Normal ship whose design name contains the candidate's class prefix, whose linked refit name differs from the candidate name and whose creation year is at most the search year. The prefix removes the space and suffix starting at the first opening parenthesis. **A failed fifth preliminary check can retain a nonempty choice.** The game can still enter generation and uses the incremented year in the final check. An empty fifth pool leads to no generator call.
6. The ordinary campaign call requests simple generation. If that override is disabled, a separate percent draw below 70 selects simple. In campaign world the observed code caps simple generation at one inner attempt and the small full-design budget at four. These are limits. The emulator does not run the hull generator or infer its success.
7. On normal generator return the final filter repeats the preliminary checks and requires the same ship type and no battle delay. Subtract each current hull's monthly price from the working balance in order. Stop at the first nonpositive remainder, excluding that ship and every later one. Arithmetic rounds to single precision. The optional `monthly_cost` helper uses `Cost() / BuildingTime(false) × multiplier × TimePenalty()`. The multiplier uses the hull's existing `isRefitSimple` flag before booking. A proposed new design's mode cannot substitute for it.

## Interpret a run

Supply either exact zero-based indexes in `Draws.choices` or five fractions in `Draws.ranks`. Ranks in [0, 1) select `floor(rank × pool size)` for each numbered trial. Reuse the same ranks across policy variants. A single candidate needs no index. These inputs control a comparison without reconstructing the game's random stream.

`Result.summary()` omits names and IDs. `scheduled` describes the nominal calendar, `eligible` the effective entry gates, `trials` the design search and `generator_calls` the modeled generator dispatch count. `requested` counts final-filter candidates **before** price screening. `modeled_starts` counts the affordable prefix that would be passed to booking. Unknown counts stay null with explicit missing-field labels and conservative lower and upper bounds. Real starts require separate evidence of distinct hulls entering Refit status. Neither a completed iterator nor a log line about intent proves that transition. The model omits constructor side effects, balance posting, later repairs and refit completion.

Run `python -B -m unittest discover -s tests -p test_refit_ai.py` from the checkout. Synthetic tests cover strict thresholds, shared state, repeated empty years, the fifth trial, missing fields, order, single precision and paired choices. Runtime parity and the cost of concurrent refit workloads remain open.
