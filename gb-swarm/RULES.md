# Ten-model comparison for GB power: rules fixed before any result

Written 1 January 2027, before any new model was run. Reference: the combined strategy in `mega/`, which the new models must beat.

## Market, timing and costs
Same as `mega/RULES.md`: limit orders in the N2EX day-ahead auction fixed at 09:15 UK, one revision 8.5 h before each hour at the market index,
the rest settled at the system price. Limit 10 MW net. GBP 0.50/MWh in the auction, GBP 1.00/MWh within the day, measured own impact on both prices.

## Periods
| Period | Use |
|---|---|
| Oct 2022 to Dec 2024, and Oct 2017 to Sep 2020 | design. Ten models are built and tuned here. Every run is logged in `trials/` |
| Oct 2020 to Jun 2021 | second check for models that need no later input. The revision has never been run on these months, the auction rule has |
| 2025 to 23 Dec 2026 | scored once per model, by the lead only. The model builders receive files that end on 31 December 2024. Earlier studies used these prices, and their findings are known, so a pass is weak evidence |
| From January 2027 | forward paper trade. The only clean test |

## Choice of the final model: on the design period only
1. A model qualifies if its later-data test passes, and on Oct 2022 to Dec 2024 its net profit is positive in both halves, at double cost and
   with a within-day fill GBP 1/MWh worse, with t of 2 or more. Where it can run on 2017 to 2020 it must also make money there.
2. It is kept if it adds to the reference: the average of its position and the reference position has a higher Sharpe ratio than the reference
   alone, in both halves of Oct 2022 to Dec 2024. Otherwise it is cut.
3. The final model is the equal average of the kept models' positions and the reference. Equal weights, because fitted weights failed
   in the portfolio study. If two kept models have daily profit correlated above 0.95, the one with the lower design Sharpe ratio is dropped.
4. The list of kept models is committed before the 2025 to 2026 scores are run.

## Marks for the final model on 2025 to 2026
1. Net profit positive in both years, t of 2 or more, positive at double cost and without the best five days.
2. Higher Sharpe ratio than the reference (2.26), and the daily gain over the reference positive in both years.
3. t of 3.2 or more, the project's mark for calling something an edge.
4. Second check, Oct 2020 to Jun 2021: net profit positive, for the members that can run there.

Ten models are compared, so a single model's t on the check period counts only from 2.8 (5% shared over ten, two-sided).
A failed mark is reported as failed. Nothing is changed after the check scores and then presented as tested.

## Second product, reported beside the main one
A version that is always flat before settlement (auction position closed at the index), because a rule against non-physical open positions is under
discussion.

## Forward test
The final model and the reference are paper traded side by side on the same hours. Orders are written before the 09:50 auction close and never edited. Missed
days count as zero. First reading after 60 days, verdict after 12 months. The model is stopped at a loss of GBP 50,000 from the highest point.

## Added after the design runs and before any 2025 to 2026 score
- **The keep rule was too easy.** Own impact grows with the square of volume, so the reference at half size with nothing added already has a Sharpe ratio of 4.33 and 2.74 in the two
  halves, against 4.11 and 2.50 at full size. A model is now kept only if its mixture beats the half-size reference in both halves.
- **Kept:** `long_memory`, `niv_density`, `gas_link`, `shape`, `analogue`. **Cut:** `continent`, `network`, `sizing`, `fleet` (mixture below the half-size reference) and `flat_index` (loses money
  in 2017 to 2020). Largest correlation between kept models 0.94. The choice is in `kept.json`.
- **Fill test added.** Two builders found that the market index is flatter inside four-hour blocks than hourly prices, as an index with block trades in it would be. All results are therefore also shown
  with the fill set to the auction price plus the block's mean move ("block fill"). Extra mark 5: the final model must stay positive in both years on block fill.
- The builders tried about 400 settings in total, and most saw 2024 while choosing, so design figures are optimistic.

## Outcome, added after the scores
Final model on 2025 to 2026: mark 1 met, mark 2 failed, mark 3 failed, mark 4 met, mark 5 met. It is rejected. The forward test therefore runs `long_memory`, the one selected model that passed the
single-model mark, with a four-hour revision (`entries/long_memory_block`). This is a change from the forward test planned above, made with the scores seen. Rules: `live/rules.md`.
