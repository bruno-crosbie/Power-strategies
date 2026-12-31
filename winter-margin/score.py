"""The test of RULES.md: turn the simulations into calibrated chances, compare with the simple rule and with the operator."""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

from model import *
from forecast import LEADS, OUT, RAW, RES, winter_of
from truth import notices

GROUP = {L: (0 if L <= 2 else 1 if L <= 4 else 2 if L <= 7 else 3 if L <= 10 else 4) for L in range(1, 15)}
LIMITS = {"tight": 5000., "very": 2500.}
FIRST = 2023


def sims():
    x = pd.concat([pd.read_parquet(OUT / f"sim_{L}.parquet") for L in LEADS], ignore_index=True)
    c = [k for k in x if k[0] == "s" and k[1:].isdigit()]
    S = x[c].values.astype("f4")
    x = x[["date", "lead", "y", "at"]].copy()
    x["w"], x["med"], x["sd"] = winter_of(x.date), np.median(S, 1), S.std(1)
    return x, S


def recent(x, col, days=21):
    """Mean error of the forecasts of the same lead over the last days already seen at the time of issue."""
    out = pd.Series(np.nan, x.index)
    for _, g in x.groupby(["lead", "w"]):
        e = (g.y - g[col]).set_axis(g.date)
        L = g.lead.iloc[0]
        r = e.reindex(pd.date_range(e.index.min(), e.index.max())).rolling(days, min_periods=7).mean().shift(L)      # the day before issue is the last one seen
        out[g.index] = r.reindex(g.date).values
    return out.fillna(0)


def calibrate(x, S, rho, first):
    """Shift and stretch the simulations of winter w with what earlier winters showed, by lead group, plus a share rho of the recent error."""
    x, Z = x.copy(), S.copy()
    x["g"] = x.lead.map(GROUP)
    x["rec"] = recent(x, "med")
    for w in range(first, x.w.max() + 1):
        for g in range(5):
            tr, te = (x.w < w) & (x.g == g) & x.y.notna(), (x.w == w) & (x.g == g)
            r = x.rec - x.rec[tr].mean()
            e = x.y - x.med - rho * r
            a = e[tr].mean()
            s = np.sqrt(((e[tr] - a) ** 2).mean() / (x.sd[tr] ** 2).mean())
            i = np.where(te)[0]
            Z[i] = (S[i] - x.med.values[i, None]) * s + (x.med.values[i] + rho * r.values[i] + a)[:, None]
            x.loc[te, ["shift", "stretch"]] = a, s
    x["fit_med"] = np.median(Z, 1)
    for q in (10, 25, 75, 90):
        x[f"q{q}"] = np.quantile(Z, q / 100, axis=1)
    for k, v in LIMITS.items():
        x[k] = chance(Z, v)
    x["short"] = chance(Z, 0.)
    return x, Z


def chance(Z, v):
    """Share of simulations below v, each spread by 300 MW so that the chance does not jump."""
    return norm.cdf((v - Z) / 300).mean(1).clip(.0005, .9995)


def operator():
    s = pd.read_parquet(RAW / "surplus.parquet")
    s = s[s.what == "surplus"].assign(lead=lambda d: (d.date - d.day).dt.days)[["date", "lead", "mw"]]
    l = pd.read_parquet(RAW / "lolp.parquet")
    noon = l.day.dt.tz_localize("UTC") + pd.Timedelta(hours=12, minutes=10)
    lt = l.t.dt.tz_convert(UK)
    d = lt.dt.tz_localize(None).dt.normalize()
    k = (l["pub"] <= noon) & (d == l.day + D) & lt.dt.hour.between(6, 21)
    q = l[k].assign(date=d[k]).sort_values("pub").drop_duplicates("t", keep="last").groupby("date").drm.min().reset_index(name="mw").assign(lead=1)
    return pd.concat([s[s.lead >= 2], q])


def baselines(x):
    """(a) month frequency, (b) regression on the operator's figure, (b2) the same with the recent error taken off."""
    x = x.merge(operator(), on=["date", "lead"], how="left")
    y = x.drop_duplicates("date").set_index("date")
    for k, v in LIMITS.items():
        for w in x.w.unique():
            for m in (10, 11, 12, 1, 2, 3):
                tr = y[(winter_of(y.index) < w) & (y.index.month == m) & y.y.notna()]
                te = (x.w == w) & (x.date.dt.month == m)
                x.loc[te, f"{k}_a"] = ((tr.y < v).sum() + .5) / (len(tr) + 1) if len(tr) else np.nan
    for w in range(2022, x.w.max() + 1):
        for L in LEADS:
            tr, te = (x.w < w) & (x.lead == L) & x.y.notna() & x.mw.notna(), (x.w == w) & (x.lead == L)
            b = np.polyfit(x.mw[tr].clip(upper=20000), x.y[tr], 1)
            p = np.polyval(b, x.mw.clip(upper=20000))
            sd = (x.y[tr] - p[tr]).std()
            x.loc[te, "b_med"], x.loc[te, "b_sd"] = p[te], sd
    x["b2_med"] = x.b_med + recent(x, "b_med")
    for k, v in LIMITS.items():
        for b in ("b", "b2"):
            x[f"{k}_{b}"] = norm.cdf((v - x[f"{b}_med"]) / x.b_sd).clip(.0005, .9995)
    return x


def tstat(d, date):
    """Mean difference and its t-value, with the days grouped by week."""
    g = d.groupby(pd.DatetimeIndex(date).to_period("W").astype(str))
    s, n, m = g.sum(), g.size(), d.mean()
    k = len(s)
    se = np.sqrt((((s - m * n) ** 2).sum()) * k / (k - 1)) / n.sum()
    return m, m / se


def auc(p, y):
    from scipy.stats import rankdata
    r, n1 = rankdata(p), y.sum()
    return (r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (~y).sum())


def choose():
    """Weight of the recent error, chosen on winter 2022/23 by Brier score of tight days. Calibration there uses 2021/22."""
    x, S = sims()
    out = {}
    for rho in (0., .25, .5, .75):
        c, _ = calibrate(x[x.w <= 2022], S[x.w <= 2022], rho, 2022)
        c = c[(c.w == 2022) & c.y.notna()]
        out[rho] = [float(((c.tight - (c.y < 5000)) ** 2).mean()), float((c.fit_med - c.y).abs().mean())]
    return out


def main():
    RES.mkdir(exist_ok=True)
    ch = choose()
    rho = min(ch, key=lambda k: ch[k][0])
    print("recent error weight", rho, ch)
    x, S = sims()
    x, Z = calibrate(x, S, rho, FIRST)
    x = baselines(x)
    x.to_parquet(OUT / "scored.parquet")
    np.save(OUT / "scored_sims.npy", Z.astype("f2") if False else Z)
    t = x[(x.w >= FIRST) & x.y.notna() & x.mw.notna() & (x.date <= "2026-12-24")]
    r = {"rho": rho, "choice": ch, "days": int(t.date.nunique()), "forecasts": len(t), "tight_days": int((t.drop_duplicates("date").y < 5000).sum()), "very_days": int((t.drop_duplicates("date").y < 2500).sum())}
    for k, v in LIMITS.items():
        o = (t.y < v).astype(float)
        b = {c: (t[f"{k}{s}"] - o) ** 2 for c, s in (("model", ""), ("month", "_a"), ("operator", "_b"), ("operator_recent", "_b2"))}
        r[k] = {"brier": {c: float(q.mean()) for c, q in b.items()}, "t": {c: tstat(b[c] - b["model"], t.date)[1] for c in b if c != "model"},
                "by_lead": {int(L): {c: float(b[c][t.lead == L].mean()) for c in b} for L in LEADS},
                "by_winter": {int(w): {c: float(b[c][t.w == w].mean()) for c in b} for w in sorted(t.w.unique())},
                "auc": {int(L): {"model": auc(t[k][t.lead == L].values, (o == 1)[t.lead == L].values), "operator": auc(t[f"{k}_b"][t.lead == L].values, (o == 1)[t.lead == L].values)} for L in LEADS}}
    r["mae"] = {int(L): {c: float((t[m] - t.y).abs()[t.lead == L].mean()) for c, m in (("model", "fit_med"), ("operator", "b_med"), ("operator_recent", "b2_med"))} for L in LEADS}
    r["mae_t"] = {int(L): tstat(((t.b_med - t.y).abs() - (t.fit_med - t.y).abs())[t.lead == L], t.date[t.lead == L])[1] for L in LEADS}
    r["cover80"] = {"all": float(((t.y >= t.q10) & (t.y <= t.q90)).mean()), **{int(w): float(((t.y >= t.q10) & (t.y <= t.q90))[t.w == w].mean()) for w in sorted(t.w.unique())}}
    r["reliability"] = [dict(lo=lo, n=int(m.sum()), mean=float(t.tight[m].mean()), seen=float((t.y[m] < 5000).mean())) for lo, hi in zip((0, .05, .1, .2, .3, .5, .7, .9), (.05, .1, .2, .3, .5, .7, .9, 1.01)) if (m := (t.tight >= lo) & (t.tight < hi)).any()]
    m = t.tight >= .5
    r["half"] = {"n": int(m.sum()), "days": int(t.date[m].nunique()), "mean": float(t.tight[m].mean()), "seen": float((t.y[m] < 5000).mean())}
    e = notices()
    e = set(e[~e.cancelled].day)
    q = x[(x.lead == 1) & (x.date >= "2023-10-01") & (x.date <= "2026-12-31") & x.mw.notna()]
    em = q.date.isin(e).values
    r["notice"] = {"days": int(em.sum()), "auc_model": auc(q.tight.values, em), "auc_operator": auc(-q.mw.values, em), "auc_very": auc(q.very.values, em),
                   "list": [dict(date=f"{a.date:%F}", tight=round(a.tight, 3), very=round(a.very, 3), med=round(a.fit_med), operator=round(a.mw), y=None if np.isnan(a.y) else round(a.y)) for a in q[em].itertuples()]}
    json.dump(r, open(RES / "score.json", "w"), indent=1, default=float)
    return r


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, default=float))
