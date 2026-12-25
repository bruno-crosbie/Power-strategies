# Five GB power ideas: rules fixed before scoring

Written 25 December 2026, before any of these rules had been run on either period.

## Common terms
- Prices: N2EX day-ahead (hourly), the Elexon market index (MID, half-hourly average of traded prices) and the
  imbalance price (SIP).
- Size: 10 MW flat in every traded period.
- Cost: £3/MWh for day-ahead to MID, £1/MWh for MID to SIP (the figures already used in this repository).
  Stress cost: £5 and £4.
- Design period: 21 Sep 2021 to 31 Dec 2024. Unseen period: 1 Jan 2025 to 23 Dec 2026, scored once.
- In each idea the direction is fixed by the reasoning, not by the data. The version with the highest design
  t-statistic is the only one scored on the unseen period.
- t-statistic: mean daily profit over every calendar day (days without a trade count as zero), Newey-West
  standard error with 5 lags.

## Pass mark (unseen period)
- **Pass**: t of at least 2.8 (one-sided 5% shared across 20 ideas), a profit in both 2025 and 2026, and a profit at
  the stress cost.
- **Watch**: profit after costs with t between 2.0 and 2.8, or t above 2.8 with one of the other two conditions failing.
- **Reject**: anything else. A rule whose best version loses money in the design period is a reject whatever it does later.

## 1. Subsidy cliff (day-ahead to MID)
Wind farms on newer subsidy contracts are not paid when the day-ahead price is negative, so some switch off once the
auction clears below zero. That removes supply the auction counted on, so the traded price should end up higher.
Trade: a standing limit order to buy every hour in the auction if it clears below X, then sell at MID.
Versions (4): X = +10, 0, -5, -10.

## 2. One-way valve (MID to SIP)
Interconnectors cushion GB. When they are already importing all they can, a shortage must be met at home and the
imbalance price can only jump up; when they are exporting all they can, a surplus has nowhere to go.
Trade: place the latest known net import within its trailing range (0 to 1). Above h buy MID and settle at SIP, below
1-h the reverse. Flow known 90 minutes before the period.
Versions (4): h = 0.90, 0.95; trailing window 7, 30 days.

## 3. Cold fleet (day-ahead to MID)
Gas plants that have been off need long, costly starts that sometimes fail. If tomorrow's peak needs far more
non-wind generation than has run in the last few days, the day-ahead price should understate the risk.
Trade: gap = forecast peak (demand minus wind, latest forecasts published by 09:00 UK the day before) minus the highest
non-wind supply seen in the last H hours up to 08:30. If the gap is above G, buy 16:00 to 20:00 UK day-ahead, sell at MID.
Versions (6): H = 48, 72; G = 0, 2, 4 GW.

## 4. Grid clock (MID to SIP)
Mains frequency drives synchronous clocks, and the operator corrects accumulated clock error. When the clock is slow it
must run the system fast, which means buying energy and a higher imbalance price.
Trade: clock error = sum of frequency deviation over the last W hours, up to 90 minutes before the period, divided by
its trailing 30-day standard deviation. Below -k buy MID and settle at SIP, above +k the reverse.
Versions (6): W = 6, 24, 72; k = 1, 2.

## 5. Once bitten (MID to SIP)
Traders hurt by an imbalance spike yesterday over-insure in the same half-hour today, pushing the system the other way.
Trade: if SIP minus MID in the same half-hour yesterday was above +S sell MID and settle at SIP, below -S the reverse.
Versions (6): S = £20, £50, £100; yesterday's same half-hour alone, or its average with the half-hours either side.

## Dropped before testing
Reading tomorrow's power price from the Balancing Reserve auction. It used to run at 08:15, before the day-ahead power
auction, but was moved to 14:00, after it (Ofgem decision, 1 October 2025), so the signal can no longer be traded.

## Addendum, written after the design period and before the unseen period was scored
- Ideas 2, 3 and 5 lost money in every design version, so they are already rejects. They are still scored once.
- Ideas 3 and 5 lost so steadily that the opposite trade is worth a test of its own. A reversal is added only if its
  best design version has t of at least 2 and still makes money at the stress cost. This is a hypothesis taken from the
  data, not from reasoning, so it is held to a higher bar: t of at least 2.9 (22 tests instead of 20).
- Data fixes made before any scoring: mains frequency readings of zero removed.
