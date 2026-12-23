"""Nothing published after a quoting time may change what a player sees then."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from dataset import FEATURES, HH, build  # noqa: E402
from forecasts import RowDependence, view  # noqa: E402
from players import Player  # noqa: E402

U = lambda s: pd.Timestamp(s, tz="UTC")


def fake(seed=0):
    g = np.random.default_rng(seed); t = pd.date_range("2022-01-01", "2022-02-01", freq="30min", tz="UTC", inclusive="left")
    pub = pd.date_range("2022-01-01", "2022-02-01", freq="3h", tz="UTC"); v = []
    for p in pub:
        tg = pd.date_range(p.floor("h"), periods=60, freq="30min"); v.append(pd.DataFrame({"publish": p + pd.Timedelta(minutes=7), "target": tg, "value": g.normal(10, 3, 60)}))
    v = pd.concat(v); a = t[g.integers(0, len(t), 400)]
    r = pd.DataFrame({"mrid": g.integers(0, 150, 400).astype(str), "publish": a, "a": a + pd.to_timedelta(g.integers(-5, 40, 400), "h"), "mw": g.uniform(0, 500, 400)})
    r["b"] = r.a + pd.to_timedelta(g.integers(1, 60, 400), "h"); r = r.sort_values(["mrid", "publish"]).drop_duplicates(["mrid", "publish"]); r["rev"] = r.groupby("mrid").cumcount()
    return {"sp": pd.DataFrame({"start": t, "sip": g.normal(100, 30, len(t)), "niv": g.normal(0, 200, len(t))}),
            "mid": pd.DataFrame({"start": t, "mid": g.normal(100, 20, len(t))}), "wind": v[v.target.dt.minute == 0], "demand": v, "remit": r}


def test_future_data_never_changes_inputs():
    raw = fake(); d0 = build(raw, U("2022-01-15"), U("2022-01-20")); cut = U("2022-01-17 09:00"); alt = {k: v.copy() for k, v in raw.items()}
    late = alt["sp"].start + 2 * HH > cut                                   # not yet public at the cut
    alt["sp"].loc[late, ["sip", "niv"]] += 1000; alt["mid"].loc[alt["mid"].start + 2 * HH > cut, "mid"] += 1000
    for k in ("wind", "demand"): alt[k].loc[alt[k].publish > cut, "value"] += 50
    alt["remit"].loc[alt["remit"].publish > cut, "mw"] += 900
    d1 = build(alt, U("2022-01-15"), U("2022-01-20")); F = list(FEATURES); before = d0.clock <= cut
    pd.testing.assert_frame_equal(d0.loc[before, F], d1.loc[before, F])
    assert not np.allclose(d0.loc[~before, F].fillna(0), d1.loc[~before, F].fillna(0))      # the change does arrive later


def test_outages_against_direct_count():
    raw = fake(1); d = build(raw, U("2022-01-15"), U("2022-01-17")); r = raw["remit"]
    for _, q in d.sample(60, random_state=0).iterrows():
        k = r[r.publish <= q.clock].sort_values(["publish", "rev"]).groupby("mrid").tail(1); k = k[(k.a <= q.start) & (k.b > q.start)]
        assert q.outage == pytest.approx(k.mw.sum() / 1000, abs=1e-9)


def test_peeking_at_other_rows_is_caught():
    class Peek(Player):
        def predict(self, X): return X.sip_last.shift(-1).fillna(X.sip_last.mean()).to_numpy()
    d = build(fake(), U("2022-01-12"), U("2022-02-01"))
    with pytest.raises(RowDependence): view(Peek(), pd.concat([d, d.assign(start=d.start + pd.Timedelta(days=31), clock=d.clock + pd.Timedelta(days=31))], ignore_index=True), U("2022-02-01"))
