"""Rules of the multi-product referee and timing of its inputs."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "v2")]
import state  # noqa: E402
from book import book  # noqa: E402
from contracts import day_hours, spec  # noqa: E402
from engine2 import RULES, Maker, Trader, play  # noqa: E402
from reference import ReferenceMaker, ReferenceTrader  # noqa: E402

FILE = ROOT / "v2/data/contracts.parquet"; real = pytest.mark.skipif(not FILE.exists(), reason="needs v2/data/contracts.parquet")
QUIET = {**RULES, "lambda": 0.0}; T = pd.Timestamp


def tiny(settle=120.0, n=3, prod="W1B", hours=168.0, price=100.0, unc=20.0):
    f = np.full(n + 1, price); return {"days": ["d"], "prod": [prod], "hours": np.array([hours]), "settle": np.array([settle]), "clock": np.arange(n + 1), "c": np.zeros(n + 1, int),
        "open": np.r_[np.ones(n, bool), False], "final": np.r_[np.zeros(n, bool), True], "left": np.arange(n, -1, -1), "maker": f, "trader": f, "public": f, "unc": np.full(n + 1, unc)}


class Fixed(Maker):
    def quote(self, q): return [(99, 1), (98, 2)], [(101, 1), (102, 2)]


class Script(Trader):
    def __init__(self, *a): self.a = list(a)
    def act(self, q): self.seen = q; return self.a.pop(0) if self.a else 0


def test_hand_worked_week():
    # buys 2 MW: 1 at 101 and 1 at 102. Settles at 120 over 168 h: 168 x (19 + 18) = 6,216
    r = play(tiny(), Fixed(), Script(2), 1, QUIET); assert r["trader"].sum() == pytest.approx(6216) and r["maker"].sum() == pytest.approx(-6216)


def test_closing_early_fixes_the_loss_and_frees_the_deposit():
    s = Script(1, 0, -1, 0, 0); r = play(tiny(), Fixed(), s, 1, QUIET)
    assert r["trader"].sum() == pytest.approx(168 * (99 - 101)) and s.seen.free == s.seen.equity == pytest.approx(500000 - 336)


def test_limits_of_both_sides():
    class Big(Maker):
        def quote(self, q): return [(99, 1000)], [(101, 1000)]
    big = lambda: Script(*[1000] * 50); lim = RULES["products"]["W1B"]["limit"]
    log = []; play(tiny(), Big(), big(), 1, QUIET, log=log); assert max(abs(e["inv"]) for e in log if e["kind"] == "trade") == lim
    poor = {**QUIET, "pot": 25000}; log = []; play(tiny(), Big(), big(), 1, poor, log=log)      # deposit 3 x 20 x 168 = 10,080 per MW
    assert max(e["pos"] for e in log if e["kind"] == "trade") == 2


def test_products_and_hours():
    assert spec("DAB", T("2023-03-01"), 10) is None and spec("DAB", T("2023-03-01"), 9) == [T("2023-03-02")] and spec("DAB", T("2023-03-01"), 11) == [T("2023-03-03")]
    assert spec("W1B", T("2023-03-01"), 9)[0] == T("2023-03-06") and spec("WEB", T("2023-03-03"), 11) is None and spec("W1B", T("2023-03-04"), 9) is None
    assert [day_hours(T(d), "base") for d in ("2023-03-26", "2023-03-27", "2023-10-29")] == [23, 24, 25]


def test_future_data_never_changes_state():
    g = np.random.default_rng(0); h = pd.date_range("2022-01-01", "2022-04-01", freq="h", tz="UTC", inclusive="left"); hh = pd.date_range("2022-01-01", "2022-04-01", freq="30min", tz="UTC", inclusive="left")
    pub = pd.date_range("2022-01-01 06:30", "2022-04-01", freq="6h", tz="UTC")
    fc = lambda k, a, b: pd.concat([pd.DataFrame({"publish": p, "day": pd.date_range(p.tz_localize(None).normalize() + pd.Timedelta(days=a), periods=b), "value": g.normal(k, 3, b)}) for p in pub])
    raw = {"n2ex": pd.Series(g.normal(100, 20, len(h)), index=h), "mid": pd.DataFrame({"start": hh, "mid": g.normal(100, 20, len(hh))}), "sp": pd.DataFrame({"start": hh, "sip": g.normal(100, 20, len(hh))}),
           "wind": pd.concat([pd.DataFrame({"publish": p, "target": pd.date_range(p.floor("h"), periods=66, freq="h"), "value": g.normal(10, 3, 66)}) for p in pub]),
           "NDFD": fc(40, 2, 13), "OCNMFD": fc(5, 2, 13), "FOU2T14D": pd.concat([fc(6, 2, 13).assign(fuel=f) for f in ("nuclear", "gas", "links")])}
    a = state.build(raw, T("2022-02-10"), T("2022-02-14")); cut = T("2022-02-12 10:30", tz="UTC"); alt = {k: v.copy() for k, v in raw.items()}
    for k in ("wind", "NDFD", "OCNMFD", "FOU2T14D"): alt[k].loc[alt[k].publish > cut, "value"] += 50
    for k, c in (("mid", "mid"), ("sp", "sip")): alt[k].loc[alt[k].start + pd.Timedelta(hours=1) > cut, c] += 500
    alt["n2ex"][alt["n2ex"].index >= T("2022-02-14", tz="UTC")] += 500                          # auctions held after the cut
    b = state.build(alt, T("2022-02-10"), T("2022-02-14")); F = [c for c in a if c not in ("base", "peak")]; k = a.clock <= cut
    pd.testing.assert_frame_equal(a.loc[k, F], b.loc[k, F]); assert not a.loc[~k, F].equals(b.loc[~k, F])


@real
def test_money_adds_to_zero_and_browser_matches():
    c = pd.read_parquet(FILE); B = book(c, "2022-01-01", "2022-07-01", list(RULES["products"])); r = play(B, ReferenceMaker(), ReferenceTrader(), 3)
    assert abs(sum(r[k].sum() for k in ("maker", "trader", "customers"))) < 1e-4 and r["trades"] > 200
    J = {k: ([None if isinstance(x, float) and x != x else x for x in v.tolist()] if isinstance(v, np.ndarray) else v) for k, v in B.items()}
    js = """const E=require(process.argv[1]);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const {B,R,M,T}=JSON.parse(s);
      const S=new E.Sim(B,R,new E.Maker(M),new E.Trader(T),3);while(S.step());console.log(JSON.stringify([S.total.maker,S.total.trader,S.total.customers,S.trades,S.low]))})"""
    o = subprocess.run(["node", "-e", js, str(ROOT.parent / "docs/terminal/js/engine.js")], input=json.dumps(dict(B=J, R=RULES, M=ReferenceMaker.PARAMS, T=ReferenceTrader.PARAMS)), text=True, capture_output=True, check=True)
    assert np.allclose(json.loads(o.stdout), [r["maker"].sum(), r["trader"].sum(), r["customers"].sum(), r["trades"], r["low"]], atol=1e-3)
