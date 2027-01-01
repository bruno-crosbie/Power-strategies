"""How much of the profit needs a single-hour fill at the market index? Auction only, hourly revision, and a revision made only in four-hour blocks.
  python fills.py      reads the saved positions of every period; writes results/fills.json"""
import json, os
import numpy as np, pandas as pd
import harness as h, combine as c
M = h.M
W = os.environ.get("SWARM_WORK", "/home/user/swarm")
RUN = {"older": ("verify", "design", "old"), "design": ("verify", "design", "new"), "second": ("second_run", "/home/user/gap/src", "old"), "check": ("check", "/home/user/locked", "new")}


def block(H, x):
    return x.groupby([H.dd, ((H.hr + 1) % 24) // 4]).transform("mean")


def main():
    out, D = {}, {}
    for w, (o, src, k) in RUN.items():
        _, _, a, b = h.PERIODS[w]
        H = pd.read_parquet(f"{src if src[0] == '/' else W + '/' + src}/mega/table_{k}.parquet")
        H = H[H.dd <= b]
        import pickle
        B = pickle.load(open(f"{W}/{o}/base_{k}.pkl", "rb"))
        P = {"reference": pd.DataFrame({"qa": B["qa"], "q2": B["q2"]}).reindex(H.index), "long_memory": pd.read_parquet(f"{W}/{o}/long_memory_{w}.parquet")}
        bl = pd.read_parquet(f"{W}/{o}/long_memory_block_{w}.parquet")
        V = H.copy(); V["mid"] = c.block_mid(H)
        for n, p in P.items():
            lines = {"auction only": (H, p.qa), "hourly revision, index fill": (H, p.q2), "hourly revision, block fill": (V, p.q2)}
            if n == "long_memory":
                lines["block revision, block fill"] = (V, bl.q2)               # decided 8.5 h before the block, traded as one four-hour product
            for l, (T, q) in lines.items():
                x = M.profit(T, p.qa, q, h.MW); r = M.score(x, a, b)
                out[f"{w}|{n}|{l}"] = {i: r[i] for i in ("net", "t", "sharpe", "drawdown", "double_cost", "half1", "half2", "by_year", "per_mwh", "no_best5")}
                D[w, n, l] = M.daily(x, a, b).net
                print(f"{w:7}{n:12}{l:28} net {r['net']:>7} t {r['t']:>5} S {r['sharpe']:>5} x2 {r['double_cost']:>7} DD {r['drawdown']:>7} nb5 {r['no_best5']:>7} {r['by_year']}")
    for l in lines:
        g = pd.concat([D[w, "long_memory", l] - D[w, "reference", "hourly revision, block fill" if l.startswith("block") else l] for w in ("second", "check")])
        z = pd.concat([D[w, "long_memory", l] for w in ("second", "check")])
        print(f"two later checks together, {l}: gain over reference {g.sum():.0f} t {M.desk.nw_t(g):.2f}; long memory {z.sum():.0f} t {M.desk.nw_t(z):.2f} Sharpe {z.mean()/z.std()*365**.5:.2f}")
        out[f"pooled|{l}"] = {"gain": round(g.sum()), "t_gain": round(float(M.desk.nw_t(g)), 2), "net": round(z.sum()), "t": round(float(M.desk.nw_t(z)), 2), "sharpe": round(float(z.mean() / z.std() * 365 ** .5), 2)}
    pd.DataFrame({"|".join(k): v for k, v in D.items()}).round(1).to_csv(f"{h.HERE}/results/daily_fills.csv", index_label="day")
    json.dump(out, open(f"{h.HERE}/results/fills.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
