"""Score the five ideas in RULES.md.

python ideas.py CACHE_DIR FORECAST_DIR design   -> every version on the design period, best one saved to chosen.json
python ideas.py CACHE_DIR FORECAST_DIR unseen   -> only the chosen versions, on the unseen period
FORECAST_DIR holds ndf.parquet and windfor.parquet (Elexon forecasts with publish times).
"""
import itertools, json, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
D0, D1, U1 = [pd.Timestamp(x, tz="UTC") for x in ("2021-09-21", "2025-01-01", "2026-12-24")]
MW, UK = 10, "Europe/London"
COST = {"da": (3.0, 5.0), "sip": (1.0, 4.0)}


def load(cache, fc):
    cache, fc = Path(cache), Path(fc)
    ts = lambda s: pd.to_datetime(s, utc=True, format="ISO8601")
    idx = pd.date_range(pd.Timestamp("2021-09-01", tz="UTC"), U1, freq="30min", inclusive="left")
    m = pd.read_parquet(cache / "mid.parquet")
    m = m.assign(t=ts(m.startTime)).drop_duplicates("t").set_index("t")
    s = pd.read_parquet(cache / "sip.parquet")
    s = s.assign(t=ts(s.startTime)).drop_duplicates("t").set_index("t").systemSellPrice
    h = pd.DataFrame({"mid": m.price.where(m.volume > 0), "sip": s, "niv": np.nan}, index=idx).drop(columns="niv")
    h["da"] = pd.read_parquet(cache / "da.parquet").set_index("t").da.reindex(idx.floor("h")).values
    f = pd.read_parquet(cache / "freq.parquet").groupby("t")["mean"].mean()
    h["dev"] = f.reindex(idx)
    g = pd.read_parquet(cache / "fuel.parquet")
    g = g.assign(t=ts(g.startTime)).drop_duplicates(["t", "fuelType"]).pivot(index="t", columns="fuelType", values="generation")
    h["net_import"] = g[[c for c in g if c.startswith("INT")]].sum(axis=1, min_count=1).reindex(idx)
    h["nonwind"] = g.drop(columns="WIND").sum(axis=1, min_count=1).reindex(idx)
    # forecast of tomorrow's peak: latest vintage published by 09:00 UK on the day before
    peak = {}
    for name, col in (("ndf", "demand"), ("windfor", "generation")):
        x = pd.read_parquet(fc / f"{name}.parquet", columns=["publishTime", "startTime", col])
        x["t"], x["p"] = ts(x.startTime), ts(x.publishTime)
        lt = x.t.dt.tz_convert(UK)
        x = x[lt.dt.hour.between(16, 19)]
        lt = x.t.dt.tz_convert(UK)
        cut = (lt.dt.tz_localize(None).dt.normalize() - pd.Timedelta(hours=15)).dt.tz_localize(UK)
        x = x[x.p <= cut].sort_values("p").drop_duplicates("t", keep="last")
        peak[name] = x.groupby(x.t.dt.tz_convert(UK).dt.date)[col].agg("max" if name == "ndf" else "mean")
    h["day"] = h.index.tz_convert(UK).date
    h["hour"] = h.index.tz_convert(UK).hour
    return h, peak["ndf"] - peak["windfor"]


# Each idea returns a position (+1, 0, -1) per half-hour.
def cliff(h, rd, X):
    return (h.da < X).astype(int)


def valve(h, rd, hi, days):
    x = h.net_import.shift(5)                      # half-hour ending two hours before the period
    lo, up = x.rolling(48 * days, min_periods=48 * 5).min(), x.rolling(48 * days, min_periods=48 * 5).max()
    u = (x - lo) / (up - lo)
    return (u > hi).astype(int) - (u < 1 - hi).astype(int)


def cold(h, rd, H, G):
    seen = h.nonwind.rolling(2 * H, min_periods=H).max()
    at = h.index.tz_convert(UK)
    s = seen[(at.hour == 8) & (at.minute == 0)]    # last half-hour ends 08:30 UK
    s.index = (s.index.tz_convert(UK).tz_localize(None).normalize() + pd.Timedelta(days=1)).date
    go = (rd - s.reindex(rd.index)) > 1000 * G
    return (h.day.map(go).fillna(False).astype(bool) & h.hour.between(16, 19)).astype(int)


def clock(h, rd, W, k):
    e = h.dev.shift(4).rolling(2 * W, min_periods=int(1.8 * W)).sum()    # data ends 90 minutes before the period
    z = e / e.rolling(48 * 30, min_periods=48 * 10).std()
    return (z < -k).astype(int) - (z > k).astype(int)


def bitten(h, rd, S, wide):
    y = (h.sip - h.mid).shift(48)
    if wide:
        y = (y.shift(1) + y + y.shift(-1)) / 3
    return (y < -S).astype(int) - (y > S).astype(int)


IDEAS = {
    "Subsidy cliff": (cliff, "da", {"X": [10, 0, -5, -10]}),
    "One-way valve": (valve, "sip", {"hi": [0.90, 0.95], "days": [7, 30]}),
    "Cold fleet": (cold, "da", {"H": [48, 72], "G": [0, 2, 4]}),
    "Grid clock": (clock, "sip", {"W": [6, 24, 72], "k": [1, 2]}),
    "Once bitten": (bitten, "sip", {"S": [20, 50, 100], "wide": [False, True]}),
}


def nw_t(x, lags=5):
    x = np.asarray(x, float)
    e, n = x - x.mean(), len(x)
    v = e @ e / n + 2 * sum((1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n for k in range(1, lags + 1))
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else 0.0


def score(h, pos, kind, a, b):
    gross = (h.mid - h.da) if kind == "da" else (h.sip - h.mid)
    ok = gross.notna() & (h.index >= a) & (h.index < b)
    p, g, day = pos[ok], gross[ok], h.day[ok]
    mwh = MW / 2 * p.abs()
    daily = lambda c: (MW / 2 * p * g - c * mwh).groupby(day).sum()
    base, stress = (daily(c) for c in COST[kind])
    yrs = base.groupby([d.year for d in base.index]).sum().round(0).to_dict()
    return {"profit": round(base.sum()), "t": round(nw_t(base), 2), "stress_profit": round(stress.sum()),
            "gross_per_mwh": round(float((p * g).sum() / max(p.abs().sum(), 1)), 2), "traded_half_hours": int(p.abs().sum()),
            "traded_days": int((mwh.groupby(day).sum() > 0).sum()), "hit": round(float((p * g)[p != 0].gt(0).mean()), 3),
            "best_5_days": round(base.nlargest(5).sum()), "by_year": yrs}, base


def main():
    h, rd = load(sys.argv[1], sys.argv[2])
    if sys.argv[3] == "design":
        chosen, allv = {}, {}
        for name, (fn, kind, grid) in IDEAS.items():
            rows = []
            for combo in itertools.product(*grid.values()):
                par = dict(zip(grid, combo))
                r, _ = score(h, fn(h, rd, **par), kind, D0, D1)
                rows.append({"params": par, **r})
                print(name, par, {k: r[k] for k in ("profit", "t", "gross_per_mwh", "traded_days", "by_year")})
            # opposite trade: tested only if it clears the bar set in the RULES.md addendum
            rev = []
            for r in rows:
                q, _ = score(h, -fn(h, rd, **r["params"]), kind, D0, D1)
                rev.append({"params": r["params"], **q})
            best = max(rev, key=lambda r: r["t"])
            if best["t"] >= 2 and best["stress_profit"] > 0:
                allv[name + " (reversed)"] = rev
                chosen[name + " (reversed)"] = best["params"]
                print("  reversed:", {k: best[k] for k in ("params", "profit", "t", "stress_profit", "by_year")})
            allv[name] = rows
            chosen[name] = max(rows, key=lambda r: r["t"])["params"]
        (HERE / "design_results.json").write_text(json.dumps(allv, indent=1))
        (HERE / "chosen.json").write_text(json.dumps(chosen, indent=1))
    else:
        chosen, out, curves = json.loads((HERE / "chosen.json").read_text()), {}, {}
        for name, par in chosen.items():
            fn, kind, _ = IDEAS[name.replace(" (reversed)", "")]
            sign = -1 if name.endswith("(reversed)") else 1
            out[name], curves[name] = score(h, sign * fn(h, rd, **par), kind, D1, U1)
            print(name, par, json.dumps(out[name]))
        (HERE / "unseen_results.json").write_text(json.dumps(out, indent=1))
        pd.DataFrame(curves).round(2).to_csv(HERE / "unseen_daily_profit.csv")


if __name__ == "__main__":
    main()
