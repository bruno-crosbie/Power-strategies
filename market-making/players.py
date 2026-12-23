"""The interface both sides of the competition implement.

A player is a model plus a behaviour. The referee (engine.py, run.py) calls:

  fit(past)            at the start of every month. `past` holds one row per slot and lead (dataset.py), only for slots
                       whose imbalance price was already public. Columns: dataset.FEATURES, `sip`, `mid`, `start`.
  predict(X)           price view in £/MWh for each row of X. X has the dataset.FEATURES columns, `start`, `clock`,
                       `public` (the referee's public forecast) and `unc` (its recent mean error). No outcomes.
                       Each row must be priced from that row alone; the referee checks this.

Then, half-hour by half-hour, for every slot between 6 h and 30 min before delivery:

  Maker.quote(q)       -> (bid, offer). Gap limits are in rules.json; the referee clips quotes that break them.
  Maker.on_trade(...)  after every 5 MW trade. The maker is told the side, never who traded.
  Trader.act(q)        -> +1 buy 5 MW at the offer, -1 sell 5 MW at the bid, 0 pass. Called again after each of its
                       trades with the new quote, at most 4 times per slot and half-hour.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Quote:
    """What a player is shown. `forecast` is the player's own predict() value for this slot and lead."""
    slot: int            # number of the slot within the delivery day
    lead: int            # half-hours before delivery, 12 ... 1
    forecast: float
    public: float        # public forecast
    unc: float           # recent mean error of the public forecast
    position: float      # own position in this slot, MW (+ long)
    bid: float = 0.0     # current quotes (trader only)
    offer: float = 0.0


class Player:
    name = "unnamed"

    def fit(self, past): ...
    def predict(self, X): raise NotImplementedError
    def new_day(self, n_slots: int): ...


class Maker(Player):
    def new_half_hour(self, first: int, last: int):
        """A new half-hour starts; slots first..last are open."""

    def quote(self, q: Quote) -> tuple[float, float]: raise NotImplementedError
    def on_trade(self, slot: int, side: int, first: int, last: int): ...


class Trader(Player):
    def act(self, q: Quote) -> int: raise NotImplementedError
