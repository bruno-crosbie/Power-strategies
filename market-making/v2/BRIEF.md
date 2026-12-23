# Brief for both sides, version 2

One side builds a market maker, the other a trader. Both see the same published data and make their own price forecast. The side
with the higher total profit in the live season from 1 January 2027 wins. The rules are locked since 23 December 2026.

## What to submit
A folder `v2/entries/<name>/` with one class:

```python
from engine2 import Maker, Trader          # play from market-making/

class MyTrader(Trader):
    name = "My trader"
    def fit(self, past): ...        # called for each month, with the rows whose delivery price was already public
    def predict(self, X): ...       # DataFrame with columns base and peak, £/MWh, one row per row of X
    def act(self, q): ...           # MW: + buys, - sells, 0 passes

class MyMaker(Maker):
    # fit and predict as above
    def quote(self, q): ...         # -> bids, offers: each a list of (price, MW), best first, up to three
    def on_trade(self, q, side, mw): ...
```

`reset()` is called before each run and the market maker's `new_hour()` every hour. `engine2.Quote` lists what `q` holds.
`reference.py` has a complete example of each side.

## Data
`v2/data/state.parquet`: one row per quoting hour and delivery day, 1 to 20 days ahead (`state.py` gives sources and timing).
Targets are `base` and `peak`, the N2EX averages of the delivery day. `predict` does not get them.

The referee turns the daily forecasts into product forecasts (`contracts.py`): a week is the mean of its days. The standard deviation
used for options comes from the past errors of your own week-ahead forecasts.

## Rules
- Quotes are remade every hour from 07:00 to 17:00. The products, lots and limits are in `README.md` and `rules.json`.
- After every customer and up to four trader orders per contract and hour, the market maker requotes.
- `unc` is the recent mean error of a public forecast. The distance from the mid-price to the best price is between 1% and 3% of it.
- The trader starts with £500,000. A position ties up 3 x `unc` per MWh, a bought option its value. At zero equity it can only reduce.
- Positions can be closed early at the current quote. The rest settles at the auction price.
- Orders placed by a person on the terminal are not part of the contest.
- Only packages in `requirements.txt`. No network access and no files outside the entry folder. `predict` must use each row alone; this is checked.

## Honour rules
- Build and tune on 2022-23 only. Do not use results from 2024 onwards to choose settings.
- Do not read the other side's sealed entry before both are revealed. The reference players are open to both.

## Test
From `market-making/`:
```
python v2/contest.py forecasts --trader v2.entries.my_trader.trader:MyTrader     # about 2 minutes on 4 cores with the reference models
python v2/contest.py play --trader v2.entries.my_trader.trader:MyTrader          # 2022-23
```
For a market maker use `--maker`. The side not named is the current entry; the reference players are `reference:ReferenceMaker` and
`reference:ReferenceTrader`. With both reference players, 2022-23 gives the market maker £1,360,174 and the trader -£298,743.
Those players do not have equal forecasts. With the forecasts swapped the trader wins, and the two leads are about equal (`fairness.py`).

## Submit
1. `python seal.py v2/entries/<name>` prints the fingerprint. Publish only that. Commit nothing from the folder yet.
2. When both fingerprints are published, both folders are committed and checked against them.
3. 2024-26 is then played once and published as a warm-up. It does not count.
4. New versions are accepted monthly, sealed the same way, and apply to later days only.
