"""Second round: both stages trained on all years since 2016. See the end of RULES.md. Writes results/round2.json."""
import json, os, pickle
import numpy as np, pandas as pd
import auction as S, model as M, study as T
from fetch import DATA


def long_table():
    O, N = T.table("old"), T.table("new")
    h = pd.read_parquet(f"{DATA}/ext/histdem.parquet")
    d = pd.to_datetime(h.SETTLEMENT_DATE, format="mixed")
    t = pd.DatetimeIndex(d).tz_localize(S.UK).tz_convert("UTC").tz_localize(None) + pd.to_timedelta((h.SETTLEMENT_PERIOD.astype(int) - 1) * 30, unit="min")
    for c, k in (("sol", "EMBEDDED_SOLAR_GENERATION"), ("ewind", "EMBEDDED_WIND_GENERATION")):
        s = pd.Series(h[k].astype(float).to_numpy(), t)
        O[c] = s[~s.index.duplicated()].sort_index().resample("h").mean().reindex(O.index)
    O["solB"] = O.sol
    ix = pd.date_range(O.index[0], N.index[-1], freq="h")
    Z = pd.concat([O, N]).reindex(ix)
    loc = ix.tz_localize("UTC").tz_convert(S.UK)
    Z["hr"], Z["dd"] = loc.hour, (loc.tz_localize(None) + pd.Timedelta(hours=1)).normalize()
    Z["pos"] = Z.groupby("dd").cumcount()
    return Z


def main():
    Z = long_table(); Z = Z[Z.dd <= T.END["new"]]
    H = Z[Z.index >= "2021-09-01"]
    p = f"{DATA}/s1_long.pkl"
    if not os.path.exists(p):
        pickle.dump(M.stage1(Z, T.START["new"], T.END["new"], days=4000), open(p, "wb"))
    DL, D0 = pickle.load(open(p, "rb")), T.auction_forecast(H, ())
    c = json.load(open(f"{T.RES}/choices.json"))["settings"]
    P0 = T.build(H, D0, c, "new", T.END["new"])
    qL = M.curve(DL, Z)[0].reindex(H.index)
    XL, levL = M.inputs2(Z)
    X, lev = M.inputs2(H)
    E = [M.ridge(H, X, lev, "2022-04-01", T.END["new"], d) for d in (365, 730, 1500)]
    e4 = M.mix(H, E + [M.ridge(Z, XL, levL, "2022-04-01", T.END["new"], 4000).reindex(H.index).where(E[0].notna())], lev)
    sizes = P0["size"]
    V = {"first version": M.profit(H, P0["qa"], P0["q2"]),
         "stage 1 on all years": M.profit(H, qL, M.join(qL, P0["e2"], c["full"], sizes)),
         "stage 2 on all years": M.profit(H, P0["qa"], M.join(P0["qa"], e4, c["full"], sizes)),
         "both on all years": M.profit(H, qL, M.join(qL, e4, c["full"], sizes))}
    out = {}
    for n, o in V.items():
        out[n] = {"choice": M.score(o, T.A, T.B), "seen": M.score(o, "2025-01-01", T.END["new"])}
        print(n, *[(k, {x: float(r[x]) for x in ("net", "t", "sharpe", "drawdown", "half1", "half2")}) for k, r in out[n].items()], sep="\n   ")
        if n != "first version":
            T.log("round 2: " + n, f"{T.A} to {T.B}", out[n]["choice"])
            out[n]["kept"], out[n]["t_gain"] = T.better(o, V["first version"])
    # the net-to-zero case: the auction position is always closed at the index
    for n, q in (("flat, first version", P0["qa"]), ("flat, all years", qL)):
        o = M.profit(H, q, q * 0)
        out[n] = {"choice": M.score(o, T.A, T.B), "seen": M.score(o, "2025-01-01", T.END["new"])}
        print(n, [(k, float(r["net"]), float(r["t"]), float(r["sharpe"])) for k, r in out[n].items()])
    pd.concat({n: M.daily(o, T.A, T.END["new"]).net for n, o in V.items()}, axis=1).round(2).to_csv(f"{T.RES}/daily_round2.csv", index_label="day")
    json.dump(out, open(f"{T.RES}/round2.json", "w"), indent=1)


if __name__ == "__main__":
    main()
