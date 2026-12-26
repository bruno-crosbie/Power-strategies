# Plan, New York desk, second phase

Written 25 December 2026, 23:10, before any profit was computed in this phase.
Known at the time of writing: the first-phase results by year, quarter and zone in `../../newyork/NOTES.md`, `../../AUDIT.md` and `locked_ny.log`, including 2025 and 2026. Not known: any split by constraint, component, outage or hour for 2025-26.

## No older-year test
The first phase searched 2005-2024 and scored 2025-26. Files start in 2002 and the fit needs about two years. No unseen year exists for this rule. The only new test is forward, from December 2026.

## Diagnostics (no selection)
Cause, year-on-year comparison, ablations, neighbours, delay, price impact and limit-price bids are run on the frozen rule. Every run is logged in `trials.csv`. None of them may change the two versions below after 2025-26 is split.

## Improved versions: two at most, reasons fixed now
**V1, constraint state.** Reason: a zone spread is the shadow price of a constraint times a shift factor. The day-ahead to real-time gap should repeat while the same lines are out and the same interface binds, and stop when they return. The frozen rule sees only decayed averages and three zone spreads. Two input groups will be tried:
- (a) day-ahead and real-time shadow price of the main interfaces, latest published day against its recent mean, with zone-hour slopes of the same form as the existing ones;
- (b) mean past gap on days whose set of transmission outages resembles the set known at the deadline for day D.
Choices: a, b, a+b, and at most three similarity widths for b.

**V2, impact-aware size.** Reason: about half the MWh is in orders at or near the 50 MW cap and the first phase charged nothing for moving the price. A cost that grows with size is added to the optimiser, using slopes measured from public bids to 2024 only. The hard cap stays as a limit.
Choices: slope multiplier 0.5, 1, 2; hurdle 1 or 2 times cost.

## Selection
- Data to 31 December 2024 only. Choose on 2007-2021 by the t-statistic of daily net profit after the measured impact; confirm on 2022-2024. A version that is not better than the frozen rule on both is reported and not used.
- The better of V1 and V2 on 2007-2024 is frozen in `forward.md`. Then each version is run once on 2025-01-01 to 2026-12-23. That result is marked "used" and cannot pass.

## Costs
$0.30/MWh supply, $0.17/MWh load as in the first phase, replaced by published charges where found, and measured own price impact.
