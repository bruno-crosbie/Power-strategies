"""What really happened: spare supply in every half-hour of the winters since October 2021.

  spare = station limits + pumped storage + hydro + wind before curtailment + battery share + net imports - demand - generation locked behind the network

  Station limits are each unit's declared maximum (MEL) from the unit panel of plant-profiles. A half-hour with missing parts is left out.
  python truth.py    writes data/truth.parquet and data/unit_peak.parquet
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get("WINTER_DATA", ROOT / "data"))
RAW = OUT / "raw"
PANEL = Path(os.environ.get("PLANT_PANEL", "/mnt/project-files/plants"))        # panel/ made by plant-profiles/build.py
UNITS = ROOT.parent / "plant-profiles" / "units.csv"
UK, HALF, D = "Europe/London", pd.Timedelta(minutes=30), pd.Timedelta(days=1)
STATION = 600          # MW used by power stations themselves (NESO Winter Outlook 2026/27)
STATIONS = ["BIOMASS", "CCGT", "COAL", "ENGINE", "NUCLEAR", "OCGT"]
CABLES = ["INTFR", "INTIFA2", "INTELEC", "INTNEM", "INTNED", "INTNSL", "INTVKL", "INTIRL", "INTEW", "INTGRNL"]
BATTERY = .5           # share of battery power that can be held through a two to three hour peak, see battery_share()
NORTH = ["SCOTEX", "SSHARN", "SSHARN3", "SSHARN7", "SSE_SP", "SSE_SP2", "SHARN"]      # nested limits on power flowing south


def local(t):
    return t.tz_convert(UK).tz_localize(None)


def constraint():
    """Generation locked behind the northern boundaries, MW: the largest excess of the day-ahead flow over its limit. Nested limits are not added."""
    a = pd.read_parquet(RAW / "constraint.parquet")
    a.columns = ["g", "t", "lim", "flow"]
    a["t"] = pd.to_datetime(a.t)
    a = a.drop_duplicates(["g", "t"], keep="last")
    p = a[a.g.isin(NORTH)].assign(x=lambda d: (d.flow - d.lim).clip(lower=0)).groupby("t").x.max()
    b6 = a[a.g == "SCOTEX"].set_index("t")
    o = pd.DataFrame({"locked": p, "b6_limit": b6.lim, "b6_flow": b6.flow})
    o.index = o.index.tz_localize(UK, ambiguous="NaT", nonexistent="NaT")
    o = o[o.index.notna()]
    o.index = o.index.tz_convert("UTC").astype("datetime64[ns, UTC]")
    return o


def panel():
    u = pd.read_csv(UNITS).set_index("u")
    kinds, peaks = [], []
    for f in sorted((PANEL / "panel").glob("*.parquet")):
        if f.stem < "2021-10" or f.stem[-2:] not in ("10", "11", "12", "01", "02", "03", "04"):
            continue
        p = pd.read_parquet(f, columns=["u", "d", "sp", "mel", "out"])
        p["kind"] = p.u.map(u.kind)
        g = p.groupby(["d", "sp", "kind"]).agg(mel=("mel", "sum"), out=("out", "sum"), n=("mel", "count")).unstack()
        g.columns = [f"{a}_{b}" for a, b in g.columns]
        kinds.append(g)
        q = p[p.sp.between(33, 40)].groupby(["d", "u"]).mel.min().to_frame("mel")
        q["morning"] = p[p.sp.between(17, 22)].groupby(["d", "u"]).mel.min()             # state of the unit when the forecast is made
        peaks.append(q.reset_index())
    g = pd.concat(kinds).groupby(level=[0, 1]).max().reset_index()
    g["t"] = pd.to_datetime(g.d).dt.tz_localize(UK).dt.tz_convert("UTC") + pd.to_timedelta((g.sp.astype(int) - 1) * 30, unit="m")
    x = pd.concat(peaks).groupby(["d", "u"])[["mel", "morning"]].max().reset_index()
    x["d"] = pd.to_datetime(x.d)
    x.to_parquet(OUT / "unit_peak.parquet")
    return g.set_index("t").drop(columns=["d", "sp"]).sort_index()


def battery_share(g):
    """Highest three-hour average output of the battery fleet against its declared limit, by winter."""
    r = g.out_BATTERY.where(g.out_BATTERY != 0).rolling(6).mean() * 2 / g.mel_BATTERY         # out is MWh per half-hour if below mel/2
    return r


def notices():
    """Electricity margin notices: the day and hours they cover, shortfall and excluded generation."""
    w = pd.read_parquet(RAW / "warnings.parquet")
    out = []
    for r in w[w.kind == "ELECTRICITY MARGIN NOTICE"].sort_values("pub").itertuples():
        s = " ".join(r.text.replace("\\r", " ").replace("\\n", " ").split())
        m = re.search(r"from\s+(\d\d):(\d\d) hrs to (\d\d):(\d\d) hrs on \w+\s+(\d\d)/(\d\d)/(\d{4})", s)
        f = lambda k: (lambda z: int(z[1]) if z else np.nan)(re.search(k, s))
        out.append(dict(pub=r.pub, day=pd.Timestamp(int(m[7]), int(m[6]), int(m[5])), start=int(m[1]), end=int(m[3]), cancelled="CANCELLATION" in s,
                        shortfall=f(r"shortfall (\d+) MW"), contingency=f(r"requirement is (\d+) MW"), excluded=f(r"(\d+) MW of generation is excluded")))
    return pd.DataFrame(out)


def build(g=None):
    g = panel() if g is None else g
    f = pd.read_parquet(RAW / "fuel.parquet").drop_duplicates(["t", "fuel"], keep="last").pivot(index="t", columns="fuel", values="mw").astype(float)
    n = pd.read_parquet(RAW / "demand.parquet").drop_duplicates(["t", "what"], keep="last").pivot(index="t", columns="what", values="mw")
    for x in (g, f, n):
        x.index = x.index.astype("datetime64[ns, UTC]")
    h = pd.DataFrame({"stations": g[[f"mel_{k}" for k in STATIONS]].sum(axis=1), "count": g[[f"n_{k}" for k in STATIONS]].sum(axis=1), "ps": g.mel_PS, "battery": g.mel_BATTERY,
                      **{k.lower(): g[f"mel_{k}"] for k in STATIONS}})
    h["hydro"], h["wind"] = f.NPSHYD, f.WIND
    for c in CABLES:
        h[c] = f[c].fillna(0) if c in f else 0.
    h["imports"] = h[CABLES].sum(axis=1)
    c = pd.read_parquet(RAW / "curtailed.parquet").set_index("t").v
    c.index = c.index.astype("datetime64[ns, UTC]")
    h["curtailed"] = c.reindex(h.index).fillna(0)
    k = constraint()
    h = h.join(k)
    h["demand"] = n.indo + STATION
    l = pd.read_parquet(RAW / "lolp.parquet")
    l["t"] = l.t.astype("datetime64[ns, UTC]")
    l = l[(l.t - l["pub"]) >= pd.Timedelta(minutes=48)].sort_values("pub").drop_duplicates("t", keep="last").set_index("t")
    h["drm"], h["lolp"] = l.drm, l.lolp
    # clean: gaps in the metering show up as zero wind, too few units, or a fall of over 5 GW in the limits against the neighbouring hours
    med = h.stations.rolling(9, center=True, min_periods=3).median()
    bad = (h.wind < 5) | (h["count"] < .8 * h["count"].rolling(48 * 7, center=True, min_periods=48).median()) | ((h.stations - med).abs() > 5000) | (h.demand < 12000)
    h["bad"] = bad
    h["spare0"] = h.stations + h.ps + h.hydro + h.wind + h.imports - h.demand                                     # without batteries and network
    h["spare"] = h.spare0 + BATTERY * h.battery + h.curtailed - np.maximum(h.locked.fillna(0), h.curtailed)
    h.loc[bad, ["spare0", "spare"]] = np.nan
    h["day"] = local(h.index).normalize()
    h.to_parquet(OUT / "truth.parquet")
    return h, g


if __name__ == "__main__":
    h, g = build()
    print(len(h), "half-hours,", int(h.bad.sum()), "left out", h.index.min(), h.index.max())
    e = notices()
    e.to_csv(OUT / "notices.csv", index=False)
    r = (g.out_BATTERY.rolling(6).mean() / g.mel_BATTERY)
    w = np.where(g.index.month >= 9, g.index.year, g.index.year - 1)
    print("battery three-hour output share", r.groupby(w).quantile([.9, .99, .999]).unstack().round(2))
    print("max ratio", (g.out_CCGT / g.mel_CCGT).quantile(.99))
