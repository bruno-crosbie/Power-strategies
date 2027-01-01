"""Second check: October 2020 to 23 June 2021. Extends the older table and scores the models that need no later input.
Needs MEGA_DATA with old/ (Elexon, mega/fetch.py), ext/{cardinal,histdem}.parquet (NESO) and N2EX_CSV, a public copy of the auction prices (UK clock labels)."""
import os, sys
import numpy as np, pandas as pd
import harness as h
import fetch, old_inputs as O, table as T
S, D = h.S, fetch.DATA
LAST = "2021-06-23"


def build():
    m = pd.read_csv(os.environ["N2EX_CSV"])
    hr = m.start_time_uk.str[:2].astype(int)                    # labels 23:00 of day D is 23:00 UK on D-1
    t = pd.DatetimeIndex(pd.to_datetime(m.date) + pd.to_timedelta((hr + 1) % 24, unit="h")).tz_localize("Europe/Paris", ambiguous="NaT", nonexistent="NaT").tz_convert("UTC").tz_localize(None)
    da = pd.Series(m.value.to_numpy(float), t); da = da[da.index.notna()]; da = da[~da.index.duplicated()].sort_index()
    A = pd.read_parquet(f"{h.SRC}/mega/table_old.parquet")
    j = pd.concat([A.da, da], axis=1, join="inner").dropna()
    print("auction copies: shared hours", len(j), "within 0.01:", round(float(((j.iloc[:, 0] - j.iloc[:, 1]).abs() < .011).mean()), 4))
    if not os.path.exists(f"{D}/final.parquet"):
        fetch.final_half_hours("2020-09-01", "2021-06-30").to_frame().to_parquet(f"{D}/final.parquet")
    idx = pd.date_range("2020-09-02", LAST + " 23:00", freq="h")
    L = lambda n: S._load(f"{D}/old", n, None)
    H = pd.DataFrame(index=idx)
    x = L("sip").set_index("t").join(L("mid").set_index("t")); x.loc[~(x.vol > 0), "mid"] = np.nan
    n, x = x.resample("h").count(), x.resample("h").mean()
    for c in ("sip", "mid", "niv"):
        H[c] = x[c].where(n[c] == 2).reindex(idx)
    H["da"] = da.reindex(idx)
    f = L("fuel").set_index("t").resample("h").mean()
    for c in f:
        H[c] = f[c].reindex(idx)
    loc = idx.tz_localize("UTC").tz_convert(S.UK)
    H["hr"], H["dd"] = loc.hour, (loc.tz_localize(None) + pd.Timedelta(hours=1)).normalize()
    H["pos"] = H.groupby("dd").cumcount()
    a, b, _ = T.cuts(H)
    H["wind"], H["windB"] = S._asof(L("wind"), idx, a), S._asof(L("wind"), idx, b)
    nd = O.nd_half()
    H["ndf"] = O.ndf_cardinal(nd)[0].resample("h").mean().reindex(idx); H["ndfB"] = H.ndf
    for c in ("sol", "ewind", "solB", "imbB", "imbB4"):
        H[c] = 0.0
    fo = pd.read_parquet(f"{D}/final.parquet").sipf.resample("h").agg(["mean", "count"])
    H = T.late(H, f"{D}/old")
    q = L("sip").set_index("t").niv
    H["niv0"], H["niv1"] = q.reindex(H.index), q.reindex(H.index + pd.Timedelta(minutes=30)).to_numpy()
    H["sipf"] = fo["mean"].where(fo["count"] == 2).reindex(H.index).where(H.sip.notna())
    k = H.index[(H.index >= "2020-09-05") & (H.index < "2020-10-01")]
    for c in ("sip", "mid", "niv", "da", "wind", "windB", "ndf", "nimp", "gas", "windo", "sipf"):
        d = (H.loc[k, c] - A.loc[k, c]).abs()
        print(f"  {c:6} largest difference from the older table in September 2020: {d.max():.3f}, hours missing later {int(H.loc['2020-10-01':, c].isna().sum())}")
    Z = pd.concat([A[A.index < "2020-10-01"], H[H.index >= "2020-10-01"][A.columns]])
    loc = Z.index.tz_localize("UTC").tz_convert(S.UK)
    Z["dd"] = (loc.tz_localize(None) + pd.Timedelta(hours=1)).normalize(); Z["pos"] = Z.groupby("dd").cumcount()
    return Z


if __name__ == "__main__" and sys.argv[1:] == ["score"]:
    for n in ("long_memory", "niv_density", "shape", "analogue"):
        h.score(n, which=("second",), log=False)
elif __name__ == "__main__":
    Z = build()
    os.makedirs(f"{D}/src/mega", exist_ok=True)
    Z.to_parquet(f"{D}/src/mega/table_old.parquet")            # then: SWARM_SRC=$MEGA_DATA/src SWARM_OUT=... python3 second.py score
