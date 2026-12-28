# Private stock playtest checklist

[REL-01](http://127.0.0.1:8774/#REL-01) protects the account during calibration. The only authorized campaign exception is the game's own write to **slot 1**, stored as `save_0.bin`. Keep that slot's previous verified backup intact. All previous campaigns remain excluded from calibration and validation.

## Before opening the game

- Close the game, let cloud saves finish and check that the selected profile belongs to this test. Stop if a save conflict appears. Leave trainers, mod loaders, tracing, timing changes, economy changes and preview changes off.
- Use the existing verified private archive for this session. Never replace the original receipt with one calculated after a campaign has changed. Use an isolated directory outside the installation and profile. Inside the checkout, only the ignored `local/` tree is suitable. Use direct paths without links or junctions.
- Keep a trusted copy of the receipt or its SHA-256 separately and privately. Compare it before verification. A receipt checks the archived files against recorded bytes. It cannot establish authenticity if someone replaces both receipt and files together.

From the checkout, set `$private` to the verified archive directory. The sample name below is a placeholder. The default profile is the current Windows user's Game Labs profile. Supply `--profile` explicitly for another known test profile.

```powershell
$game = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
$private = 'local\private-before-play'
python -B tools/playtest.py verify --game $game --private $private
```

**For a future first baseline only**, when no prior archive exists and no campaign has changed, use `python -B tools/playtest.py record --game $game --private $private` with a fresh destination. Recording creates independent copies of the profile's top-level `.bin` files and a receipt, then verifies them. It refuses existing destinations. An interrupted copy is unusable. Never add reports or other files inside the archive. Neither mode writes to the installation or profile.

## Calibrate and check again

1. Check the build and the strict pre-play result. Stop on any failure. Confirm the previous slot 1 file is backed up before allowing the game to change it. No other slot has an exception.
2. Start a fresh stock calibration campaign in the game. Verify the slot shown by the game. If it suggests another slot, stop. Record setup and the initial map state privately before End Turn. Keep independent holdouts separate.
3. Exit normally and wait for all saves to settle. Verify the same original archive again. Use the exception **only** for this authorized run.

```powershell
python -B tools/playtest.py verify --game $game --private $private --test-slot 1
```

4. Check `verified_private_copies`, `campaigns_unchanged` and `test_slot_changed`. The exception still requires the original private copy and a nonempty live slot 1 file. A changed digest cannot prove that the game wrote a valid new campaign. Missing, added or altered protected slots, damaged backups, non-stock declarations, loader markers and unsupported builds stop verification.
5. Review `auxiliary_changes` privately. It counts changed, new or missing non-campaign binaries, including preferences the stock game may update. A nonzero count needs explanation before declaring equivalent settings. Preserve every private copy, including the prior settings. Never overwrite a live profile to resolve a discrepancy.
6. With all changes off, reopen only the disposable calibration campaign in the game. Check nation, date, slot, finances, fleet and settings against the saved checkpoint. Close and verify again. Record the observed result separately. `live_reload_verified` always stays false in this file checker. Without an observed reload and settings comparison, the rollback rehearsal remains open.

The tool checks the supported Steam build, known loader markers, selected compiled files and data tables. Stock declarations describe the planned setup. They cannot detect every runtime change or certify clean play. If any check fails, stop, preserve both versions and investigate privately. No restore command is provided. Keep private paths, file hashes, log contents and save data out of Git and board notes.

## Test with generated files

```powershell
python -B -m unittest discover -s tests -p test_playtest.py
```

The tests use temporary profiles and a simulated installation. They exercise receipt validation, slot isolation, independent copies, settings drift, path restrictions and failure handling. They provide no evidence of an actual game reload.
