"""Joins the kept models with the reference and scores the result. Rules in RULES.md.

  python combine.py design | check | second      check = 2025 to 2026, run once after kept.json was committed
"""
import json, os, sys
import numpy as np, pandas as pd
import harness as h
M, desk = h.M, h.desk

ALL = ["long_memory", "niv_density", "flat_index", "continent", "network", "gas_link", "shape", "sizing", "fleet", "analogue"]
COLS = ["net", "per_year", "per_mwh", "t", "sharpe", "drawdown", "worst", "double_cost", "fill1worse", "no_best5", "half1", "half2", "mwh", "by_year"]


def block_mid(H):
    """Single-hour fill estimated as auction price plus the block's mean move from auction to index. The index mixes single hours with four-hour
    block trades, so it is flatter inside a block than hourly prices are, which flatters hourly trades."""
    return H.da + (H.mid - H.da).groupby([H.dd, ((H.hr + 1) % 24) // 4]).transform("mean")


def sh(H, qa, q2, a, b):
    return float(M.score(M.profit(H, qa, q2, h.MW), a, b)["sharpe"])


def final(P, names):
    """Equal average of the positions. Trades that offset each other inside the average are netted before costs."""
    return sum(P[n].qa for n in names) / len(names), sum(P[n].q2 for n in names) / len(names)


def main(w):
    k, _, a, b = h.PERIODS[w]
    H, B = h.table(k), h.base(k)
    end = str(min(pd.Timestamp(b), H.dd.max()).date()); H = H[H.dd <= end]
    ref = pd.DataFrame({"qa": B["qa"], "q2": B["q2"]}).reindex(H.index)
    P = {n: pd.read_parquet(f"{h.OUT}/{n}_{w}.parquet") for n in ALL if os.path.exists(f"{h.OUT}/{n}_{w}.parquet")}
    P["reference"] = ref
    mid = (pd.Timestamp(a) + (pd.Timestamp(end) - pd.Timestamp(a)) / 2).normalize()
    halves = [(a, str((mid - pd.Timedelta(days=1)).date())), (str(mid.date()), end)] if w != "design" else [(a, "2023-11-15"), ("2023-11-16", end)]
    V = H.copy(); V["mid"] = block_mid(H)
    out, D = {}, {}
    small = [sh(H, ref.qa / 2, ref.q2 / 2, *x) for x in halves]
    print("half-size reference Sharpe by half", small)

    def line(n, qa, q2):
        r = h.report(H, qa, q2, a, end, (ref.qa, ref.q2))
        D[n] = M.daily(M.profit(H, qa, q2, h.MW), a, end).net
        r["mixed_halves"] = [sh(H, (qa + ref.qa) / 2, (q2 + ref.q2) / 2, *x) for x in halves]
        z = M.score(M.profit(V, qa, q2, h.MW), a, end)
        r["block_fill"] = {"net": z["net"], "sharpe": float(z["sharpe"]), "t": float(z["t"])}
        g = D[n] - D.get("reference", D[n]); r["gain_by_year"] = {int(y): round(v) for y, v in g.groupby(g.index.year).sum().items()}
        out[n] = r
        print(f"{n:12} net {r['net']:>7} t {r['t']:>5} S {r['sharpe']:>5} DD {r['drawdown']:>7} x2 {r['double_cost']:>7} f1 {r['fill1worse']:>7} nb5 {r['no_best5']:>7} gain {r['gain']:>7} t {r['t_gain']:>5} mix {r['mixed_halves']} block {r['block_fill']} {r['by_year']} gains {r['gain_by_year']}", flush=True)
    for n in ["reference"] + [x for x in ALL if x in P]:
        line(n, P[n].qa, P[n].q2)
    kept = json.load(open(f"{h.HERE}/kept.json"))["kept"] if os.path.exists(f"{h.HERE}/kept.json") else [n for n in ALL if n in P and all(x > y for x, y in zip(out[n]["mixed_halves"], small))]
    kept = [n for n in kept if n in P]
    print("kept", kept); C = pd.DataFrame(D).corr().round(2); print(C.to_string())
    qa, q2 = final(P, ["reference"] + kept)
    line("final", qa, q2)
    line("final, flat", qa, q2 * 0)
    line("ref, flat", ref.qa, ref.q2 * 0)
    os.makedirs(f"{h.HERE}/results", exist_ok=True)
    pd.DataFrame(D).round(2).to_csv(f"{h.HERE}/results/daily_{w}.csv", index_label="day")
    pd.DataFrame({"qa": qa, "q2": q2}).to_parquet(f"{h.OUT}/final_{w}.parquet")
    json.dump({"period": [a, end], "half_size_reference": small, "lines": out, "correlation": C.to_dict()}, open(f"{h.HERE}/results/{w}.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    main(sys.argv[1])
