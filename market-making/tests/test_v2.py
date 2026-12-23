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
from contest import MAKER, TRADER, load  # noqa: E402
from contracts import day_hours, spec  # noqa: E402
from engine2 import RULES, Maker, Trader, play  # noqa: E402
from options import expand, greeks, price  # noqa: E402
from reference import ReferenceMaker, ReferenceTrader  # noqa: E402

FILE = ROOT / "v2/data/contracts.parquet"; real = pytest.mark.skipif(not FILE.exists(), reason="needs v2/data/contracts.parquet")
QUIET = {**RULES, "lambda": 0.0, "cap": 0.05}; T = pd.Timestamp        # QUIET: hand-worked examples use a £1 distance from the mid-price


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


def test_largest_distance_from_mid_price():
    log = []; play(tiny(), Fixed(), Script(1), 1, {**RULES, "lambda": 0.0}, log=log); assert next(e["price"] for e in log if e["kind"] == "trade") == pytest.approx(100 + 0.03 * 20)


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


def option_week(F=100.0, sd=20.0, settle=130.0, n=3):
    B = tiny(settle, n, price=F); sd = np.full(n + 1, sd); return expand({**B, "start": ["2023-01-09"], "end": ["2023-01-15"], "sdm": sd, "sdt": sd, "sdp": sd, "k0": np.array([F]), "kstep": np.array([10.0])})


class OneOption(Maker):
    """Quotes 7 / 9 for the call struck at 100 and nothing useful elsewhere."""
    def quote(self, q): return ([(7, 2)], [(9, 2)]) if q.kind == 1 and q.strike == 100 else ([(-9, 1)], [(999, 1)])


class BuyCall(Trader):
    def __init__(self, x): self.x, self.seen = x, []
    def act(self, q):
        if q.kind != 1 or q.strike != 100: return 0
        x, self.x = self.x, 0; self.seen.append(q); return x


def test_hand_worked_option():
    # the week settles at 130, so the 100 call pays 30. 2 MW at 9: 168 x 2 x (30 - 9) = 7,056. The gap 2 is inside the cap of 0.05 x 20 each side
    B = option_week(); s = BuyCall(2); r = play(B, OneOption(), s, 1, QUIET); assert r["trader"].sum() == pytest.approx(7056) and r["maker"].sum() == pytest.approx(-7056)
    v = price(100, 100, 20, 1)[0]; assert v == pytest.approx(20 / np.sqrt(2 * np.pi), abs=1e-5)                       # at the money: sd / sqrt(2 pi)
    assert s.seen[1].free == pytest.approx(500000 - 168 * 2 * 9) and s.seen[1].equity == pytest.approx(500000 + 168 * 2 * (v - 9))      # a bought option ties up its value
    s = BuyCall(-2); r = play(B, OneOption(), s, 1, QUIET); assert r["trader"].sum() == pytest.approx(168 * 2 * (7 - 30))
    assert s.seen[1].equity - s.seen[1].free == pytest.approx(2 * 168 * RULES["deposit"] * 20)
    assert play(option_week(settle=80.0), OneOption(), BuyCall(2), 1, QUIET)["trader"].sum() == pytest.approx(-168 * 2 * 9)


def test_calls_puts_and_week_agree():
    for F, K, sd in ((100, 90, 20), (80, 120, 15), (-5, 0, 30)):
        assert price(F, K, sd, 1)[0] - price(F, K, sd, -1)[0] == pytest.approx(F - K); g = greeks(F, K, sd, 1); h = 0.01
        assert g["delta"] == pytest.approx((price(F + h, K, sd, 1)[0] - price(F - h, K, sd, 1)[0]) / (2 * h), abs=1e-4) and g["vega"] == pytest.approx((price(F, K, sd + h, 1)[0] - price(F, K, sd - h, 1)[0]) / (2 * h), abs=1e-3)
    log = []; play(option_week(), ReferenceMaker(), BuyCall(3), 1, QUIET, log=log); B = option_week(); mid, n = {}, 0
    for e in log:                                                                    # inside one hour without trades in between, mids obey put-call parity
        if e["kind"] != "quote": mid = {}; continue
        if e["c"] == 0: mid = {}
        if e["bids"] and e["offers"]: mid[e["c"]] = (e["bids"][0][0] + e["offers"][0][0]) / 2
        c = e["c"]
        if c and B["kind"][c] < 0 and 0 in mid and c - 5 in mid and c in mid: n += 1; assert mid[c - 5] - mid[c] == pytest.approx(mid[0] - B["strike"][c], abs=1e-3)
    assert n > 3


@real
@pytest.mark.parametrize("M, T", [(ReferenceMaker, ReferenceTrader), (load(MAKER).__class__, load(TRADER).__class__)])
def test_money_adds_to_zero_and_browser_matches(M, T):
    c = pd.read_parquet(FILE); B = book(c, "2022-01-01", "2022-07-01", list(RULES["products"])); log = []; r = play(B, M(), T(), 3, log=log); X = expand(B)
    assert abs(sum(r[k].sum() for k in ("maker", "trader", "customers"))) < 1e-4 and r["trades"] > 200
    traded = [e for e in log if e["kind"] == "trade"]; assert sum(X["kind"][e["c"]] != 0 for e in traded) > 50 and not any(RULES["products"][X["prod"][e["c"]]].get("display") for e in traded)
    assert all(abs(e["inv"]) <= RULES["products"][X["prod"][e["c"]]]["limit"] for e in traded) and r["low"] > 0
    J = {k: ([None if isinstance(x, float) and x != x else x for x in v.tolist()] if isinstance(v, np.ndarray) else v) for k, v in B.items()}
    js = """const E=require(process.argv[1]);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const {B,R,M,T}=JSON.parse(s);
      const S=new E.Sim(B,R,new E.Maker(M),E.trader(T),3);while(S.step());console.log(JSON.stringify([S.total.maker,S.total.trader,S.total.customers,S.trades,S.low]))})"""
    o = subprocess.run(["node", "-e", js, str(ROOT.parent / "docs/terminal/js/engine.js")], input=json.dumps(dict(B=J, R=RULES, M=M.PARAMS, T=T.PARAMS)), text=True, capture_output=True, check=True)
    assert np.allclose(json.loads(o.stdout), [r["maker"].sum(), r["trader"].sum(), r["customers"].sum(), r["trades"], r["low"]], atol=1e-3)


JS = ROOT.parent / "docs/terminal/js"


def node(code, **data):
    pre = "const [E,X]=[process.argv[1],process.argv[2]].map(require);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const I=JSON.parse(s);const near=(a,b,e=1e-6)=>{if(!(Math.abs(a-b)<e))throw Error(a+' is not '+b)};"
    subprocess.run(["node", "-e", pre + code + "})", str(JS / "engine.js"), str(JS / "tools.js")], input=json.dumps(data), text=True, capture_output=True, check=True)


def test_risk_and_scores_by_hand():
    node("""const B={kind:[0,1],strike:[NaN,100],hours:[168,168],prod:['W1B','OPT']};
      near(X.change(B,[{c:0,n:2,F:100,sd:0,left:1}],-0.1),2*168*-10); near(X.change(B,[{c:0,n:2,F:100,sd:0,left:.5}],-0.1),2*168*-5);
      const P=[{c:1,n:1,F:100,sd:20,left:1}];near(X.change(B,P,.3,1,true),168*(30-20*0.3989422804),1e-3);near(X.delta(B,P[0]),.5);
      const Q=X.score([{c:0,side:1,mw:2,price:100,hours:168},{c:0,side:-1,mw:1,price:100,hours:168},{c:1,side:1,mw:1,price:5,hours:168}],c=>c?[6,false]:[110,true]);
      near(Q.hit,.5);near(Q.settled,2);near(Q.win,3360);near(Q.lose,-1680);near(Q.rows[2].result,168);""")


@real
def test_own_prices_and_profit_breakdown():
    c = pd.read_parquet(FILE); B = book(c, "2022-01-01", "2022-05-01", list(RULES["products"]))
    J = {k: ([None if isinstance(x, float) and x != x else x for x in v.tolist()] if isinstance(v, np.ndarray) else v) for k, v in B.items()}
    node("""for(const k in I.B)if(Array.isArray(I.B[k]))I.B[k]=I.B[k].map(x=>x===null?NaN:x);const B=E.expand(I.B),S=new E.Sim(B,I.R,new E.Maker(I.M),new E.Trader(I.T),3),ex=[1,2].map(w=>new X.Explain(B,w));
      let r=1,mine=0;const rnd=()=>E.u(5,r++);S.log=[];
      while(S.step()){for(const c in S.book){const b=S.book[c],R=I.R.products[B.prod[c]];if(R.display||rnd()>.05)continue;const s=rnd()<.5?1:-1;if(rnd()<.5)S.order(+c,s,R.lot);else S.place(+c,s,R.lot,b.mid-s*rnd()*.06*B.unc[b.k])}
        for(const e of S.log){for(const x of ex)x.event(e,S.clock);if(e.maker===2)mine++}for(const x of ex)x.hourEnd(S.now,S.clock);S.log=[]}
      if(mine<3)throw Error('only '+mine+' orders were taken');near(S.total.maker+S.total.trader+S.total.customers+S.total.you,0,1e-4);
      ex.forEach((x,i)=>{const w=i+1;let v=S.done[w];for(const c of S.live)if(S.pos[w][c]||S.cash[w][c]){const a=x.at[c];v+=S.cash[w][c]+S.pos[w][c]*B.hours[c]*X.worth(B,c,a.F,a.sd)}near(x.sum(0).total,v,1e-3)});""", B=J, R=RULES, M=ReferenceMaker.PARAMS, T=ReferenceTrader.PARAMS)


def test_rules_are_locked():
    import hashlib
    L = json.loads((ROOT / "v2/locked.json").read_text()); assert RULES["locked"] and L == {f: hashlib.sha256((ROOT / "v2" / f).read_bytes()).hexdigest() for f in L}


def test_predict_must_use_each_row_alone():
    from contest import predict
    d = pd.DataFrame({"x": np.arange(50.0), "base": 1.0, "peak": 1.0, "settled": False})
    class Fair:
        def predict(self, X): assert "base" not in X; return pd.DataFrame({"base": X.x, "peak": X.x})
    class Peeks:
        def predict(self, X): return pd.DataFrame({"base": X.x.mean() + X.x, "peak": X.x})
    assert predict(Fair(), d).shape == (50, 2)
    with pytest.raises(ValueError): predict(Peeks(), d)
