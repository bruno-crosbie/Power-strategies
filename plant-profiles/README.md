# GB power station profiles and outage notices

Half-hourly behaviour of 329 large GB units (242 stations and batteries) from January 2019 to December 2026, and a score of the outage notices published since June 2017. Page: `docs/plants/`.

## Results
- Accepted offers since February 2019 total £14.17bn. Gas received £12.19bn, and five stations received 39% of that.
- The offers of a gas unit change by 11% or less while the national margin is between 5 and 15 GW. An idle unit asks 34% more at 2.5 to 5 GW, and 6.1 times its usual mark-up under 2.5 GW (324 hours, 20 units).
- Test 1, habits persist: passed. The rank correlation of tight-day mark-ups between consecutive winters averages 0.76 (pass mark 0.5). Part of this reflects lasting differences in age and start cost.
- 37% of 8,091 unplanned full outages lasted clearly longer than first stated, and 31% clearly shorter. RWE was late in 21% of outages and Coryton Energy in 83%.
- Test 2, company habits improve the return-time forecast: the company factor failed (t -1.04). Boosted trees passed the rule (log error 7% lower, t 2.12), but the median miss was 6.1 h against 5.1 h for the stated date.

## Check against Ofgem
Payments on 8 January 2025 to Connah's Quay, Rye House and Sutton Bridge come to £18.8m, against "just over £19m" in Ofgem's November 2025 review. Tight days in the winters 2022-23 to 2024-25 come to 43, 18 and 29, against 51, 23 and 30. Payments to waiting units come to £131m, £12m and £43m, against £87m, £14m and £36m.

## Run
```
pip install -r requirements.txt
export PLANT_DATA=/path/to/data
python fetch.py units && python fetch.py bod pn mel out boa cash dyn market remit
python gas.py
python build.py        # one table of half-hours per month
python export.py       # station profiles and results/
python returns.py      # test 2
python notices.py      # company scores
python page_data.py    # overview, replay days and offer stack
```
The download takes several hours and is resumable.

## Limits
- Running costs are estimates. Efficiency is assumed by age, gas is a daily average price and start costs are excluded.
- UK carbon prices for 2026 come from a secondary source. Prices before May 2021 are yearly averages of the EU allowance.
- Day-ahead bids by company are not public. Offers here are those sent to the balancing mechanism.
- The company is the one registered for the unit today, so older records may belong to a previous owner.
- 1,233 of 2,031 sudden losses of output were matched to a notice. The others are unmatched, which does not mean unreported.
- The stored energy of a battery is not published. A battery that was passed over may have been empty.
- High offers are not evidence of a breach of any rule.

Definitions and tests: `RULES.md`. Contains BMRS data © Elexon Limited and public sector information licensed under the Open Government Licence v3.0.
