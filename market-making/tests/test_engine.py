"""Rules of the referee, checked on made-up and real sessions.  Run: python -m pytest tests -q"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from engine import RULES, play_day, uniforms  # noqa: E402
from entries.challenger.trader import Challenger  # noqa: E402
from entries.consensus.maker import ConsensusMaker  # noqa: E402
from maker.quoting import ReferenceMaker  # noqa: E402
from players import Maker, Trader  # noqa: E402
from run import sessions  # noqa: E402
from seal import fingerprint  # noqa: E402

VIEWS = ROOT / "data/views.parquet"
real = pytest.mark.skipif(not VIEWS.exists(), reason="needs data/views.parquet (python run.py forecasts)")
NO_CUSTOMERS = {**RULES, "lambda": 0.0}


class Script(Trader):
    """Buys 5 MW n times at the first quote of slot 0, then passes."""
    def __init__(self, n, side=1): self.n, self.side = n, side
    def act(self, q):
        if q.slot == 0 and self.n: self.n -= 1; return self.side
        return 0


class Rule(Trader):
    def act(self, q):
        mid, h = (q.bid + q.offer) / 2, (q.offer - q.bid) / 2; e = 0.4 * (q.forecast - mid)
        return 0 if abs(e) - h <= 1.0 else (1 if e > 0 else -1)


def flat(m=1, price=100.0, sip=130.0):
    f = np.full((m, 12), price); return 0, np.full(m, sip), np.full(m, 40.0), f, f, f


def test_hand_worked():
    # fair 100, half-gap 4 + 0.05 x 40 = 6 -> offer 106. After a buy: +3 reaction, +0.2 x 5 MW position -> offer 110.
    r = play_day(*flat(), ReferenceMaker(), Script(2), 1, NO_CUSTOMERS)
    assert r["trader"] == pytest.approx(5 * 0.5 * ((130 - 106) + (130 - 110)))
    assert r["maker"] == pytest.approx(-110.0) and r["customers"] == 0


def test_buying_raises_offer_and_selling_lowers_bid():
    for side in (1, -1):
        log = []; play_day(*flat(), ReferenceMaker(), Script(4, side), 1, NO_CUSTOMERS, log=log)
        px = [e[5] for e in log]; assert len(px) == 4 and all((b - a) * side > 0 for a, b in zip(px, px[1:]))


def test_pressure_reaches_neighbouring_slots():
    m = ReferenceMaker(); m.new_day(5); m.on_trade(2, 1, 0, 4)
    assert m.carry[2] > m.carry[1] == m.carry[3] > m.carry[0] == m.carry[4] > 0


def test_limits_enforced():
    class Greedy(Trader):
        def act(self, q): return 1
    class Wide(Maker):
        def quote(self, q): return q.forecast - 50, q.forecast + 50
    r = play_day(*flat(3), ReferenceMaker(), Greedy(), 1, NO_CUSTOMERS); assert (r["pos"] == RULES["limit"]).all()
    log = []; r = play_day(*flat(1), Wide(), Script(1), 1, NO_CUSTOMERS, log=log)
    assert log[0][5] == pytest.approx(100 + RULES["cap"]) and r["clipped"] > 0


def test_uniforms():
    x = uniforms(3, np.arange(200_000)); assert abs(x.mean() - 0.5) < 0.005 and 0 <= x.min() and x.max() < 1


@real
def test_profits_sum_to_zero():
    for s in list(sessions(pd.read_parquet(VIEWS)))[100:130]:
        r = play_day(*s[1:], ReferenceMaker(), Rule(), 5); assert abs(r["maker"] + r["trader"] + r["customers"]) < 1e-6


CONSENSUS = lambda p: dict(base=p["half"], width=0, react=p["first"], **{k: p[k] for k in ("more", "keep", "spill", "skew", "near")})
CHALLENGER = lambda p: dict(trust=p["weight"], **{k: p[k] for k in ("theta", "step", "decay", "smooth")})
PAIRS = [(ReferenceMaker, Rule, ReferenceMaker.PARAMS, dict(trust=.4, theta=1)),
         (ConsensusMaker, Challenger, CONSENSUS(ConsensusMaker.PARAMS), CHALLENGER(Challenger.PARAMS))]


@real
@pytest.mark.parametrize("maker,trader,M,T", PAIRS, ids=["reference", "entries"])
def test_matches_browser_engine(maker, trader, M, T):
    S = list(sessions(pd.read_parquet(VIEWS)))[::37]; days = []
    for name, slot0, sip, unc, fm, ft, ref in S:
        r = play_day(slot0, sip, unc, fm, ft, ref, maker(), trader(), 7); assert abs(r["maker"] + r["trader"] + r["customers"]) < 1e-6
        J = lambda a: [None if not np.isfinite(x) else float(x) for x in np.ravel(a)]
        days.append(dict(slot0=slot0, sip=J(sip), unc=J(unc), maker=J(fm), trader=J(ft), ref=J(ref), out=[r["maker"], r["trader"], r["customers"]]))
    js = """const MM=require(process.argv[1]);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const {days,R,M,T}=JSON.parse(s);
      const f=a=>Float64Array.from(a,x=>x==null?NaN:x);console.log(JSON.stringify(days.map(d=>{const r=MM.run({slot0:d.slot0,sip:f(d.sip),unc:f(d.unc),start:[0,d.sip.length],
      maker:f(d.maker),trader:f(d.trader),ref:f(d.ref)},R,M,T,7);return [r.maker[0],r.trader[0],r.customers[0]]})))})"""
    o = subprocess.run(["node", "-e", js, str(ROOT.parent / "docs/market-making/js/mm-engine.js")], input=json.dumps(dict(days=days, R=RULES, M=M, T=T)), text=True, capture_output=True, check=True)
    assert np.allclose(json.loads(o.stdout), [d["out"] for d in days], atol=1e-6)


def test_revealed_code_matches_published_fingerprints():
    rows = [r.split("`") for r in (ROOT / "entries/FINGERPRINTS.md").read_text().splitlines() if "`entries/" in r and "FINGERPRINT`" not in r]
    assert len(rows) == 2
    for r in rows: assert fingerprint(str(ROOT / r[1])) == r[3]
