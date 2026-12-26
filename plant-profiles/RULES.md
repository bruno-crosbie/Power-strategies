# Definitions and tests, fixed on 26 December 2026 before any result was computed

## Period
Power station records: 1 January 2019 to 24 December 2026 (metered output by unit starts in 2019). Outage notices: 1 June 2017 to 24 December 2026.

## Running cost of a combined-cycle gas unit
cost = (gas + 0.184 x carbon) / efficiency + 2.5 (£/MWh)

- gas: ONS System Average Price for the day. carbon: UK allowance (EU before May 2021) + £18/t Carbon Price Support.
- 0.184 t of CO2 per MWh of gas (gross basis). 2.5 £/MWh is an assumed variable operating cost.
- efficiency (gross basis) is an assumption by age: 0.45 opened before 1998, 0.49 for 1998-2007, 0.52 for 2008-2018, 0.57 for 2019 onward. No start cost is included, so the mark-up of a unit offered from cold contains its start cost.
- Check: every price result is repeated with efficiency 0.03 higher and lower.

## Tightness
Margin = Elexon's derated margin forecast published at least 12 hours before the half-hour. A tight day has a margin under 5 GW at any half-hour from 16:00 to 20:00 UK time (Ofgem's definition in its November 2025 review, used to compare counts).

## Behaviour measures
- Offer price: average offer price over all MW between the schedule and the unit's limit. Mark-up = offer price minus running cost.
- Start: metered output rises through 10% of capacity after at least 1 h below it.
- Trip: metered output falls from over 30% to under 5% of capacity within one hour, the schedule stays over 30%, and no accepted bid explains it.
- Waiting unit: on a tight day, limit over 50% of capacity but schedule zero in all of 16:00-20:00.
- Balancing income = accepted offer and bid cash flows (Elexon indicative). Margin over cost uses the running cost above.
- Battery skipped: system short, offer price at least £5 below the final system price, spare power over 20% of capacity, no offer accepted.

## Test 1: habits persist
Station mark-up on tight days in one winter (Oct-Mar) against the next, Spearman rank correlation over stations with 5 or more tight-day records in both. Persistent if the average over winters is over 0.5.

## Test 2: company habits improve return-time forecasts
Unplanned full outages of 100 MW or more (stated availability under 10% of capacity), first notice, stated length 2 h to 60 days. Actual return = first half-hour after the start when the unit's declared limit is over 50% of capacity for 2 h running. Outages not returned within 90 days are capped there.

- Forecasts of the hours from first notice to return: (a) stated end; (b) stated end x one factor for all, by stated length; (c) b with a shrunken company factor; (d) boosted trees on stated length, company, fuel, cause group, hour, month and the unit's last overruns.
- Fit on notices published before 1 January 2023, choose on 2023, score once on 1 January 2024 to 30 September 2026.
- Score: mean absolute error of log hours, and median absolute error in hours. Company habits are useful only if (c) or (d) beats (b) on the unseen period with a t-value over 2 (outages grouped by month).

## Correction made after the first scoring of Test 2 (26 December 2026)
The first scoring read the stated end from a single message. Some companies split one outage into several adjoining messages, so their stated end was far too early. The stated end now joins the messages live ten minutes after the first notice. The unseen period was therefore scored twice. No model setting, date or pass mark was changed.
First scoring (log error): stated 0.900, one factor 0.895, company factor 0.924, trees 0.872.
