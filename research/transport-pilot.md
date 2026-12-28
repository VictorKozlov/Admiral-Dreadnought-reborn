# Automated transport payment check

[ECO-22](http://127.0.0.1:8774/#ECO-22) · [Transport accounting](http://127.0.0.1:8774/#ECO-05) · [Ordinary payment reference](expense-operands.md)

The [programmatic pilot](../debug/AdmiralLab/TransportPilot.cs) runs one isolated settlement on the registered German 1940 opening. Germany starts at 99% transport capacity, Britain at 100% and France at 101%. All three have a stored income loss of 12.5%. The registration checks every other decompressed opening byte against the archived original.

The pilot opens Continue Campaign, selects the verified third slot through the stock save picker and releases the loading screen. The expense observer arms on the exact opening and verifies the pinned input again before calling the game's normal turn action. The observed turn uses the usual countdown, iterator, stop conditions and save callback. The pilot leaves decisions for the player. The external operator checks the exit, parks the private loader and restores the before snapshot.

The programmatic build has its own request, run identifier and observer version. The earlier passive builds are unchanged. Each action requires the expected phase and a stable control or view. The driver admits one dispatch. The game uses Unity's normal rendering and update loop. A launch can take desktop focus. Payment admission uses inputs, prices and accepted ledger entries. Performance comparisons record focus separately.

## Reproduce the offline checks

Build [AdmiralLab](../debug/AdmiralLab/Build.ps1) into separate scratch directories using `-Target TransportRouteTests`, `-Target ExpenseOperandsTests` and `-Target TransportPilot`. The first two targets execute stand-alone checks. The pilot target compiles against the isolated game's verified interop assemblies. Run `python -B -m unittest tests.test_transport_payment_input tests.test_invoice_observation tests.test_expense_operands tests.test_verify_study` with the optional MessagePack and LZ4 readers.

The [receipt reader](../tools/invoice_receipt.py) admits Q008 only through the controlled expense path. It needs the sealed exit, exact parked binaries and registered copy of the opening. Successful reconciliation can establish the service fee and direct shortage charge for this isolated settlement. Combat damage, blockade lift and clean historical payments require their own evidence.
