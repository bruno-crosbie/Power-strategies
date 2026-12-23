# Brief for the trader

Build a trading program that makes more money than the market maker in this simulator. The market maker is written
separately. The higher total profit in the live season wins.

## What to submit
A folder `entries/<name>/` with a class that extends `players.Trader`:

```python
class MyTrader(Trader):
    name = "My trader"
    def fit(self, past): ...        # monthly, only rows whose imbalance price was already public
    def predict(self, X): ...       # £/MWh view for each row, from that row alone
    def act(self, q): ...           # +1 buy 5 MW at q.offer, -1 sell 5 MW at q.bid, 0 pass
```

`players.py` documents every field. `trader/reference.py` is a complete working example.

## Rules
- Each half-hour of delivery is quoted 12 times, from 6 h to 30 min ahead. Up to 4 trades of 5 MW per quote, 20 MW held per
  half-hour. The quote usually moves against you after each trade. Trading back closes a position early.
- Positions left at delivery settle at the imbalance price (`sip`).
- Quotes are at most £6/MWh from their mid-price (`rules.json`). Passing is free.
- Inputs: the columns in `dataset.FEATURES`, plus `public` (a public forecast) and `unc` (its recent error).
- `predict` is checked for use of other rows. An entry that fails the check is not played.
- Only packages in `requirements.txt`. No network access and no reading of files outside the entry folder.

## Honour rules
- Build and tune on 2022-23 only. Do not use 2024-26 results to choose settings.
- Do not read the market maker's sealed entry before both are revealed. The reference market maker is open to both sides.

## Test
```
python run.py forecasts --trader entries.my_trader.trader:MyTrader
python run.py play 2022-01-01 2024-01-01 --trader entries.my_trader.trader:MyTrader
```
`data/state.parquet` is needed first (see README). The reference trader scores -£458,226 against the reference market maker.

## Submit
1. `python seal.py entries/<name>` and publish the fingerprint only.
2. When the market maker's fingerprint is also published, both folders are committed and checked.
3. New versions are accepted monthly, sealed the same way, and apply to later days only.
