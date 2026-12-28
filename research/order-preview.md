# February orders

[DES-02](http://127.0.0.1:8774/#DES-02) turns [the February repair](first-orders.md) into a short offline decision. You command the fictional Coast Squadron. A convoy needs two operational ships in January 1911. Gull must be ready for a fleet review in July. You have one overloaded yard.

## Run the prototype

From the repository root, use Python 3.10 or later.

```
python -B scripts/order_preview.py --html reports/order-preview.html
python -B -m unittest discover -s tests -p "test_order_preview.py"
```

Open the generated file in a browser with JavaScript enabled. Use a fresh filename for each export. After generation, the file runs offline without Python, the game or the board. It records nothing between page loads.

- Choose **Flagship first** or **Escort first**, then **Compare plans**. The highlighted column is your draft. Back or Escape returns to the same draft.
- **Try all three jobs in February** checks a proposed additional order. The game model refuses Kite because the three ships need 12,900 tons and the yard has 9,050. Previewing the escort option releases space without issuing the order.
- **Cancel draft** resets the schedule to continued construction. **Skip planning and keep building** takes that schedule straight to confirmation. Changing the yard rule selects a different simulation for the same draft.
- **Review order** lets you check the cost and consequences again. Only **Confirm and advance** opens the March report. Replay to try a different schedule under the same rule.

## What to check

Use Tab and Shift+Tab to move, arrows to choose a schedule or rule, Space to toggle hints, and Enter or Space on buttons. In a dialog, Escape returns to the previous control. Check a narrow phone layout and a wide desktop layout, with and without hints. Verify the focus outline is visible throughout. Mission outcomes are written in words as well as color.

Under either yard rule, the flagship schedule leaves 230 unreserved crew in February. The escort schedule leaves 70. Paused builds retain their reservations. February closes at $54.89m or $50.69m respectively. The same figures open March. Kite enters service 18 months earlier under the escort schedule while Gull arrives seven months later. Check the two deadlines independently, even when the number of available ships is identical.

**Keep building** exposes a different constraint later. Under the inferred rule, month 20 opens at −$10.77m. The model rejects Kite for lack of cash. The next scheduled order succeeds in month 32 and Kite enters service in month 42. Under gradual overload, month 20 opens at $95.04m, the first order succeeds and Kite enters service in month 30. The forecast reads those decisions and commissioning dates from the replay. The February test of all three jobs is a separate capacity check.

## Evidence and limits

The generator reads the existing six [Coast scenarios](../scripts/first_orders.py) and replays each one to retrieve February and March figures from the monthly ledgers. It checks that the comparison still agrees, that the rejected order changes neither the vessel history nor February cash, and that the alternate schedule is affordable. Only the selected February draft and yard rule vary. Hull designs, crew supply, budgets and later orders follow the fixture. The first two months of charges shown cover vessels alone. The cash calculation also includes research, training and shipping.

The report applies proposed mission deadlines to simulated closing states. It cannot demonstrate a successful battle, historical accuracy or player enjoyment. [DES-03](http://127.0.0.1:8774/#DES-03) compares simulated first commands under identical economies and [DES-08](http://127.0.0.1:8774/#DES-08) checks the attainable outcomes independently.
