# Definitions and tests, fixed on 31 December 2026 before any forecast was scored

The past margins (`truth.py`) had been computed and compared with the operator's figures when these rules were written, so the thresholds were chosen
with their frequency known. No forecast had been made.

## The quantity
Spare supply (MW) in a half-hour = declared limits of the power stations + pumped storage + hydro + wind before curtailment + half of battery power
+ net imports - national demand - 600 MW station demand - generation locked behind the northern network boundaries (at least the wind that was curtailed).

- Declared limits are each unit's maximum export limit. A unit that is available but cold counts, so spare supply is higher than what can be reached at short notice.
- Half of battery power: about the highest share held for three hours by the fleet in 2026 (99th percentile 0.54).
- Locked generation: largest excess of the day-ahead flow over its limit on the nested boundaries SCOTEX, SSHARN and SSE-SP. Published since January 2023. Before that only curtailed wind is taken off.
- Net imports are what the market delivered. Exports are not added back.
- The value of a day is its lowest half-hour between 06:00 and 21:30 UK time.
- A tight day is below 5 GW. A very tight day is below 2.5 GW.
- A shortage day (below zero after the emergency measures) has not happened in the period. Its probability cannot be tested, only its ingredients can.

## Period
October to March, October 2021 to 24 December 2026. Each test winter is forecast by a model fitted on the winters before it only.
Settings are chosen on winter 2022/23 (fitted on 2021/22). Test winters: 2023/24, 2024/25, 2025/26 and 2026/27 to date, scored once.

## Forecast
Made at 12:00 UTC on day D-L for L = 1 to 14 with what was public then: the 00 UTC ECMWF ensemble (51 members), unit availability published by 09:29 UTC,
the operator's notices and forecasts published by 12:10 UTC, and outturn of the days before. Network limits are those of the issue day.

## Comparisons
- (a) the share of tight days in the same month over the earlier winters
- (b) the operator's published surplus for that day (Elexon OCNMFD), turned into a probability and a range by regression on the earlier winters. For L = 1, where that
  forecast does not reach, the operator's derated margin at noon. For NESO surplus at L = 2 to 14 the latest version published by 12:10 UTC

## Marks
1. Tight days: Brier score over L = 1 to 14 below both (a) and (b), with t over 2 against each (days grouped by week).
2. The same for very tight days.
3. Size: mean absolute error of the day's lowest spare supply below (b) for each of L = 1, 3 and 7.
4. Reliability: the 80% range holds 75 to 85% of days, and among days given a tight chance of 50% or more the observed share is within 10 points of the mean chance.
5. Margin notices: on winter days from October 2023, the chance at L = 1 ranks days with a notice above others with a ROC area over 0.80 and above the operator's own derated margin.
6. Winter simulation: for each winter 2021/22 to 2025/26, the number of tight days lies in the simulated 80% range in at least four of five.
7. Winter simulation against the operator: derated margin within 1.5 GW of its 5.9 GW for 2026/27.
8. Trade: buy 16:00-20:00 in the day-ahead auction and settle at the system price on days where the chance of a very tight day made at noon on D-2 is 20% or more. GBP 1/MWh cost.
   The project's mark is t over 3.2. Prices of these years have been used by other studies here.
