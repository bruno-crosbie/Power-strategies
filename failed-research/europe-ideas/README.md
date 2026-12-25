# Five European energy ideas

Research only. No live job.

## Summary
Five ideas for power and gas outside Great Britain were tested. The rules, versions and pass marks were committed in
[`RULES.md`](RULES.md) before any score was produced. All five were cut. None had a t-statistic above 0.3 on unseen data.

## Findings
Net profit is for 1 MW after costs. The unseen period is 2025 for ideas 1, 2, 4 and 5, and January 2025 to April 2026 for idea 3.

| # | Idea | Chosen version | Versions | Development net, EUR/MWh (t) | Unseen net, EUR/MWh (t) | Unseen net, EUR | Unseen trade days | Verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | Switched-off sunshine (Netherlands) | Buy at or below EUR -30 | 4 | -25.64 (-0.97) | +6.40 (0.21) | +397 | 20 | Cut |
| 2 | Swiss early opinion (France) | Price gap of EUR 40, both sides | 12 | +6.52 (2.28) | -8.00 (-3.44) | -33,180 | 321 | Cut |
| 3 | Gas-hour breadth (TTF gas) | k = 2.0, q = 0.5, one day | 8 | +0.40 (2.20) | -0.01 (-0.09) | -2 | 250 | Cut |
| 4 | Tired reactors (France) | 95% quantile, 18:00-21:00 | 6 | +5.88 (0.76) | +0.83 (0.06) | +72 | 29 | Cut |
| 5 | Cornered grid (Netherlands) | Gap of EUR 25, one day | 6 | -14.63 (-3.42) | -5.49 (-0.60) | -2,315 | 122 | Cut |

- **Idea 2** made money in 2022, 2023 and 2024, then lost in nine of twelve months of 2025. The chosen version was the best of 12.
- **Idea 3** earned most of its development profit in 2022, when gas prices were extreme. It lost money in 2023 and 2024.
- **Ideas 1 and 5** lost money in development, so they failed before the unseen year was scored.
- **Ideas 1 and 4** traded on only 20 and 29 unseen days, so a small edge cannot be ruled out. The evidence for one is absent.
- **Reversing idea 5** also lost money in development. The settlement charges a different price for surplus and shortage in
  some periods, so both directions can lose.
- **Cost of holding any position:** in 2025 an untimed 1 MW position lost EUR 5 to 10/MWh in France and EUR 11 to 18/MWh in the
  Netherlands, in either direction, including the EUR 3 cost. A signal has to beat that first.

## Limitations
- Data came from public GitHub copies of the official sources, not the sources themselves. Joins and time zones were checked,
  but the copies were not compared with the originals.
- Holding a deliberate imbalance is encouraged by the Dutch grid operator when it helps the system. The French rules on it
  were not checked.
- The EUR 3/MWh and EUR 0.05/MWh costs are assumptions. No verdict changes at double cost.
- The TTF series does not state its contract roll dates, so price changes near month end were excluded.
- French nuclear output is the revised series, not the values visible at the time.

## Data
Raw data is not stored here because reuse rights for some prices are unclear.

| Data | Original source | Copy used |
|---|---|---|
| Day-ahead prices, 26 zones | ENTSO-E | github.com/josepaulonunes/european-electricity-tracker |
| Dutch and French imbalance prices, quarter-hourly day-ahead prices | TenneT, RTE, ENTSO-E | github.com/CCFU2016/imbalance-analysis |
| TTF gas, daily close | Not stated | github.com/Terentyi/TTF-Econometrics- |
| French nuclear output | RTE through ODRE | Downloaded directly |

## Run
Set `EUROPE_DATA` to the data folder, then `python study.py dev` and `python study.py unseen`. Requires pandas, numpy and openpyxl.
