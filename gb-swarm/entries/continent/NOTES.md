# continent: continental prices published after the GB auction

Idea: the GB auction closes 09:50 UK on D-1, the continental one is published about 12:00 to 13:00 UK. At the revision the gap between them is news.

Method: `flow` = net imports implied by the sign and size of the gap to FR, BE, NL, DE_LU, DK_1, NO_1, IE_SEM (ridge refitted daily on 60 days to D-2), less the
last imports seen. It is one extra input to the reference revision ridge (monthly refit). Auction orders are the reference ones.

| | net | t | Sharpe | halves | double cost | fill1worse | gain | t_gain | corr | mixed Sharpe (by half, reference in brackets) |
|---|---|---|---|---|---|---|---|---|---|---|
| design | 357,768 | 4.78 | 3.40 | 276,866 / 80,903 | 231,413 | 273,751 | +4,412 | 0.83 | 1.00 | 3.39: 4.14 (4.12), 2.50 (2.48) |
| 2017-20 | 271,429 | 8.79 | 6.05 | 201,659 / 69,771 | 178,184 | 211,543 | -1,192 | -1.89 | 1.00 | 6.06: 8.91 (8.92), 3.23 (3.25) |

What the data say
- The gap is real news for the index, not for the trade. GB price dear against the continent (`res`, GB price less the one usual for these continental prices):
  MID falls below the auction price, slope -0.28 (t -3.7) in Oct 2022 to 2023 and -0.15 (t -3.9) in 2024. Top tenth: MID 14 and 5 GBP/MWh below the auction.
- System price less MID does not react: slope -0.04 (t -0.7) and -0.02 (t -0.5), and the same after taking off the reference forecast.
  The move is in MID, the price at which the revision trades, so neither leg of this trade can collect it. It would need a fill near the
  auction price between about 13:00 UK and the MID window. There are no data here to test that.
- Implied flow explains the change of imports (correlation 0.72 to 0.75).

Cables: the sign and the null hold inside each stable spell: to Feb 2023, Mar to Dec 2023, from 29 Dec 2023 (Viking). Correlation of `res` with mid - da:
-0.25, -0.11, -0.16; with sip - mid: 0.00, 0.00, -0.01. So capacity changes do not produce the result. Spell dates are from memory.

Variants: 9, every one printed with 2024 beside 2022-23, and the revision ones with the older years before the final pick, so neither is a clean confirmation (2 logged design runs, same model; the first failed on the old table)
- revision inputs (design gain): flow +4.4k; res -0.9k; spd (gap against its two weeks) -3.7k; res+news -26.9k; all four -26.7k
- auction inputs from day D-1 prices: gap1 +1.0k (t 0.1); gap1, res1, con1 -1.5k
- earliest decision that may use day D: none +3.0k, 16:00 UK +4.4k (used), 19:00 UK +2.0k

Timing
- Continental prices: public about 12:00 UK by the brief; the file has no publication stamp. The first two hours of D (decided before 16:00 UK) use the previous
  day's value. A delay past 16:00 UK (a market decoupling) is not modelled. Scrambling all continental prices not yet allowed left `flow` unchanged on three days,
  two of them clock changes. File clock: UTC, hourly changes line up with GB prices best at zero shift for FR and IE in both seasons.
- Missing hours are filled from up to two hours before, missing IE days from the day before. FX is a constant 0.86.

Doubts
- The gain is noise-sized and negative in 2019-20. Before 2021 GB cleared jointly with the continent, so the idea does not apply there; prices start in 2019, earlier = reference.
- It passes the letter of the keep rule (both design halves up by 0.02 Sharpe) but is a copy of the reference (correlation 1.00). Verdict: cut.
- Bench: an entry without `auction` fails on the old table (`positions` does not trim B["qa"]). This entry returns the reference orders to avoid it.
