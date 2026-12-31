"""Study results for the page: docs/winter/data/results.json, past.json and whatif.bin."""
import json
import numpy as np
import pandas as pd
from forecast import LEADS, OUT, RAW, RES, winter_of
from live import PAGE
from model import UK
from truth import notices

r = {"score": json.load(open(RES / "score.json")), "trade": json.load(open(RES / "trade.json")), "winter": json.load(open(RES / "winter.json"))}
h = pd.read_parquet(OUT / "truth.parquet")
t = h.index.tz_convert(UK)
day = h[(t.hour >= 6) & (t.hour < 22) & h.spare.notna()]
low = day.groupby("day").agg(y=("spare", "min"), drm=("drm", "min"), n=("spare", "size"))
low = low[low.n >= 26]
r["seen"] = {int(w): dict(days=len(g), tight=int((g.y < 5000).sum()), very=int((g.y < 2500).sum()), drm_tight=int((g.drm < 5000).sum())) for w, g in low.groupby(winter_of(low.index))}
# 80% ranges of the first version, printed at the first comparison and kept as the scored result of mark 6
r["first_version"] = {2021: [42, 78], 2022: [35, 70], 2023: [25, 54], 2024: [33, 63], 2025: [34, 64]}
# the margin notices against the operator's own margin at the moment of issue
l = pd.read_parquet(RAW / "lolp.parquet")
e = notices()
e = e[~e.cancelled]
rows = []
for d, g in e.groupby("day"):
    a = g.loc[g.shortfall.idxmax()]
    lt = l.t.dt.tz_convert(UK)
    m = (l["pub"] <= a["pub"]) & (l["pub"] >= a["pub"] - pd.Timedelta(hours=2)) & (lt.dt.tz_localize(None).dt.normalize() == d) & (lt.dt.hour >= a.start) & (lt.dt.hour < a.end)
    q = l[m].sort_values("pub").drop_duplicates("t", keep="last")
    w = h[(h.day == d) & (t.hour >= a.start) & (t.hour < a.end)]
    s = {x["date"]: x for x in r["score"]["notice"]["list"]}.get(f"{d:%F}", {})
    rows.append(dict(day=f"{d:%F}", start=int(a.start), end=int(a.end), shortfall=int(a.shortfall), excluded=int(a.excluded), operator=round(float(q.drm.min())), lolp=float(q.lolp.max()), spare=None if w.spare.isna().all() else round(float(w.spare.min())),
                     locked=round(float(w.locked.max())), imports=round(float(w.imports.mean())), tight=s.get("tight"), very=s.get("very"), battery=round(float(w.battery.mean()))))
r["notices"] = rows
x = day.assign(w=winter_of(day.day))
r["cables"] = {int(w): dict(hours=len(g) / 2, mean=round(float(g.imports.mean())), export=round(float((g.imports < 0).mean()), 3)) for w, g in x[x.spare < 5000].groupby("w")}
r["gap"] = {int(w): round(float((g.drm - g.y).median())) for w, g in low.groupby(winter_of(low.index))}
r["battery"] = {int(w): round(float(g.battery.mean())) for w, g in x.groupby("w")}
PAGE.mkdir(parents=True, exist_ok=True)
(PAGE / "results.json").write_text(json.dumps(r, separators=(",", ":"), default=float))
s = pd.read_parquet(OUT / "scored.parquet")
s = s[(s.w >= 2023) & (s.date <= "2026-12-24")]
p = []
for d, g in s.groupby("date"):
    g = g.set_index("lead").reindex(LEADS)
    f = lambda c, k=1: [None if np.isnan(v) else (round(float(v), 3) if k < 1 else int(round(v))) for v in g[c]]
    if d in low.index:
        p.append(dict(d=f"{d:%F}", y=int(low.y[d]), drm=int(low.drm[d]) if np.isfinite(low.drm[d]) else None, q10=f("q10"), q50=f("fit_med"), q90=f("q90"), p=f("tight", .1), b=f("tight_b", .1)))
(PAGE / "past.json").write_text(json.dumps(p, separators=(",", ":")))
np.load(OUT / "whatif.npy").tofile(PAGE / "whatif.bin")
print({f.name: f.stat().st_size for f in PAGE.iterdir()})
print(json.dumps([r["notices"], r["cables"], r["gap"], r["battery"], r["seen"]]))
w = np.load(OUT / "whatif.npy").astype(float) * 10
m = w[..., 0] + w[..., 1] + w[..., 2] - w[..., 3] - w[..., 4] + .5 * r["winter"]["now"]["battery_mw"]
print("what-if base", (m < 5000).sum(1).mean(), (m < 2500).sum(1).mean())
