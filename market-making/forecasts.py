"""Monthly walk-forward: fits each player on the past only and stores its price view for every slot and lead."""
from __future__ import annotations

import numpy as np
import pandas as pd

from dataset import FEATURES, LEADS
from maker.fair_price import Ridge

EPOCH = pd.Timestamp("2021-07-01", tz="UTC")
PUBLIC_INPUTS = ["mid_last", "mid_d1", "sip_last", "niv_last", "sp_sin", "sp_cos"]
HIDDEN = ["sip", "mid"]                             # outcomes, never passed to predict()


class RowDependence(AssertionError): ...


def add_public(d: pd.DataFrame, first: pd.Timestamp) -> pd.DataFrame:
    """The referee's public forecast (small ridge, six inputs) and its mean error over the previous 28 days."""
    d = d.copy(); d["public"] = np.nan
    for m0, te, past in months(d, first - pd.Timedelta(days=30)):
        d.loc[te.index, "public"] = Ridge(PUBLIC_INPUTS).fit(past).predict(te)
    e = (d.sip - d.public).abs()[d.lead == 6]
    unc = e.shift(LEADS + 2).rolling(28 * 48, min_periods=48).mean()       # known 6 h before delivery
    d["unc"] = d.start.map(pd.Series(np.round(unc.to_numpy(), 1), index=d.start[d.lead == 6]))
    d["public"] = np.round(d.public, 1)
    return d


def months(d: pd.DataFrame, first: pd.Timestamp):
    for m0 in pd.date_range(first.normalize().replace(day=1), d.start.max(), freq="MS"):
        te = d[(d.start >= m0) & (d.start < m0 + pd.offsets.MonthBegin(1))]
        # the first quote for the month is 6 h before it starts; a price is public 30 min after its slot ends
        past = d[(d.start < m0 - pd.Timedelta(hours=7)) & d.sip.notna()]
        if len(te) and len(past): yield m0, te, past


def view(player, d: pd.DataFrame, first: pd.Timestamp, check=True) -> pd.Series:
    out = pd.Series(np.nan, index=d.index)
    for m0, te, past in months(d, first):
        player.fit(past.copy())
        X = te.drop(columns=HIDDEN)
        p = np.asarray(player.predict(X.copy()), float)
        if check:                                   # a row priced alone or in another batch must get the same price
            k = np.random.default_rng(len(te)).choice(len(te), 40, replace=False)
            again = np.concatenate([np.asarray(player.predict(X.iloc[[i]].copy()), float) for i in k])
            if not np.allclose(p[k], again, atol=1e-6, equal_nan=True):
                raise RowDependence(f"{player.name}: predict() used other rows in {m0:%Y-%m}")
        out[te.index] = np.round(p, 1)
    return out
