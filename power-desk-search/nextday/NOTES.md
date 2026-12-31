# Next-day desk: no strategy handed in

Search period 2001-2024 (ICE), 2003-2024 (New England auction), about October 2020-2024 (PJM, Indiana), 2020-2024 (California).
295 comparisons are in `trials.csv`, plus about 30 exploratory tables by day, month, range and volume. Code in `research/`.
No 2025-26 price file was requested. PJM's own site is blocked from this session, so there is no PJM auction history before late 2020.

## What the EIA hubs are
- Mass Hub, SP15, NP15: swaps that settle on the day-ahead auction. Premium = ICE price less auction.
- PJM West, Indiana: swaps that settle on real-time. To lock in ICE less day-ahead you must also buy in the auction with a virtual bid.
- Mid-C, Palo Verde: physical delivery, no auction at the same point in the EIA data.
- The EIA index covers trades from 06:00 to 11:00 Central (eia.gov/electricity/wholesale).
- Peak hours used: hour ending 8-23 Eastern, 7-22 Pacific. EIA's MISO data are in Eastern Standard Time, so Indiana is one hour off the ICE block in summer.

## Unconditional premium
| Hub | Trades | Assumed cost $/MWh | Net $/MWh | t |
|---|---|---|---|---|
| Mass Hub against auction | 4,988 | 0.25 | -0.20 | -2.0 |
| PJM West against auction | 984 | 1.25 | -0.52 | -2.0 |
| PJM West against real-time | 954 | 0.25 | 0.83 | 0.7 |
| SP15 against auction | 1,095 | 0.25 | 1.05 | 2.4 |
| NP15 against auction | 324 | 0.40 | 1.29 | 1.3 |
| Indiana against real-time | 166 | 0.50 | 6.44 | 3.5 |
- SP15 is the only liquid one, and with positions scaled by risk its t is 1.7. The premium is mostly pay for spike days.
- Indiana trades on about 40 days a year at a median of 800 MWh, one contract. There is nothing to fill against.
- Costs are assumptions. The ICE fee table was on a blocked host. $0.25 covers fees and part of the bid-offer; PJM adds $1.00 for charges on virtual bids.

## Ideas that failed
1. Baskets of hubs scaled by risk: best t 1.4 of eight, 1.3 without Indiana.
2. Walk-forward model of the premium from earlier data: PJM West alone t 2.6 on 114 trades. Trained on all hubs, t 1.7-1.9 on 44-81 trades, 1.3 in 2023-24, and about zero or negative at the day's worst price.
3. Limit orders after a jump from the last auction: no version is convincing with conservative fills.
4. Virtual bids priced off ICE: both sides together, no t above 1.8. Selling SP15 alone shows t up to 6.6 against the 5-minute price, but virtual bids settle at the 15-minute price, where t is 0.5 or less.
5. SP15 against NP15 matched virtual bids, hours 9-16: t 4.9 overall, but $0.51/MWh and t 0.6 in 2024.
6. Mid-C and Palo Verde against California: the gap changes sign with season, about the size expected from the carbon cost on imports and the wheeling charge on exports. I did not price those charges. Trading it needs physical transmission.

## The trap: New York results and Mass Hub
New York posts its auction while ICE Mass Hub is trading: about 09:32-09:35 in the sampled months since 2014, about 09:50-10:05 in those before, from file times in the monthly archives.
Those prices predict New England's auction beyond the ICE average. Trading on them at the ICE average shows t 6.5.
That is not achievable: the average includes trades made before New York posted. At the day's worst price it loses $0.33-0.44/MWh before costs.
Time-stamped ICE trades would settle it. Daily data cannot, so a locked test would not either.

## Best lead, outside this universe: California off-peak virtual supply
Sell day-ahead, buy back at the 15-minute price, hour ending 23-6, half SP15 and half NP15.
- Gross $/MWh by year 2020-24: 2.37, 1.65, 2.41, 2.21, 1.22.
- Charges: market services about $0.14-0.16/MWh, bid segment $0.005 (CAISO rate books), and a share of residual unit commitment uplift.
- Uplift paid by financial firms per MWh of virtual supply, from the monitor's annual tables: $0.97 (2021), 1.09 (2022), 1.76 (2023), 0.32 (2024). 2020 is assumed equal to 2021.
| Version | Net $/MWh | t | 2023-24 t | Net at double costs |
|---|---|---|---|---|
| Every day | 0.74 | 2.6 | 1.7 | -0.44 |
| Saturday, Sunday, Monday | 1.83 | 4.3 | 2.5 | 0.65 (2023-24: -0.08) |

Why it is not handed in:
- It is not an ICE trade, and the weekend filter was picked after seeing all years, 2023-24 included.
- Uplift is charged by hour on net virtual supply. I only have annual averages over supply that is partly netted, so a pure seller may pay more. At 1.5 times the average, the weekend t for 2023-24 is 1.3.
- It fails the double-cost mark in 2023-24. My estimate of a pass is about 10%.
- California's day-ahead market redesign in 2026 changes these charges.
Next step: hourly uplift rates (CAISO charge code 6806) from a settlement statement.
