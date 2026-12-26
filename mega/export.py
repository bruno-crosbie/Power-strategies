"""Data for docs/mega/ from the results. Run after study.py, checks.py and round2.py."""
import json, os
import numpy as np, pandas as pd
import final as F, model as M, study as T
from fetch import DATA

OUT = f"{M.HERE}/../docs/mega/data"
J = lambda n: json.load(open(f"{T.RES}/{n}.json"))


def fig(x):
    s = x.cumsum()
    return dict(net=round(x.sum()), sharpe=F.sharpe(x), drawdown=round((s - s.cummax().clip(lower=0)).min()))


def main():
    os.makedirs(OUT, exist_ok=True)
    D = {k: pd.read_csv(f"{T.RES}/daily_{f}.csv", index_col=0, parse_dates=True) for k, f in (("new", "score"), ("old", "older"))}
    daily = {k: {"first": f"{d.index[0]:%Y-%m-%d}", "auction": d.auction_net.round().astype(int).tolist(), "both": d.both_net.round().astype(int).tolist()} for k, d in D.items()}
    json.dump(daily, open(f"{OUT}/daily.json", "w"), separators=(",", ":"))
    # beside the present paper book and the battery
    d = D["new"].both_net
    bk = F.book("2025-07-01", "2026-11-30")
    b = json.load(open(f"{M.HERE}/../docs/battery/data/summary.json"))
    ba = pd.Series(b["daily"], pd.to_datetime(b["days"]))["2026-01-01":] * 10
    x, y = d.reindex(bk.index), d.reindex(ba.index)
    beside = {"book": fig(bk), "combined": fig(x), "sum": fig(x + bk), "corr_book": round(float(x.corr(bk)), 2),
              "battery": {**fig(ba), "per_year": round(ba.mean() * 365.25)}, "trading_2026": {**fig(y), "per_year": round(y.mean() * 365.25)}, "corr_battery": round(float(y.corr(ba)), 2)}
    json.dump(beside, open(f"{T.RES}/beside.json", "w"), indent=1)
    q = D["new"].groupby(pd.PeriodIndex(D["new"].index, freq="Q"))[["auction_net", "both_net"]].sum().round()
    s = {"score": J("score"), "older": J("older"), "checks": J("checks"), "round2": J("round2"), "choices": J("choices"), "beside": beside,
         "quarters": [[str(k), int(a), int(c)] for k, a, c in q.itertuples()]}
    json.dump(s, open(f"{OUT}/summary.json", "w"), separators=(",", ":"))
    # days for the replay: the best and worst eight and the latest 24 of the test
    h = pd.read_parquet(f"{DATA}/hours_score.parquet")
    n = d["2025-01-01":]
    pick = {**{k: "among the best eight" for k in n.nlargest(8).index}, **{k: "among the worst eight" for k in n.nsmallest(8).index}}
    for k in n.index[-24:]:
        pick.setdefault(k, "latest")
    days = []
    for k in sorted(pick):
        g = h[h.dd == k]
        r = lambda c, p=1: [None if pd.isna(v) else round(float(v), p) for v in g[c]]
        days.append({"d": f"{k:%Y-%m-%d}", "why": pick[k], "hr": [int(v) for v in g.index.tz_localize("UTC").tz_convert("Europe/London").hour], "da": r("da"), "mid": r("mid"), "sip": r("sip"),
                     "qa": [round(v * 10, 1) for v in g.qa], "q2": [round(v * 10, 1) for v in g.q2], "e": r("e2"), "net": [round(v) for v in g.net]})
    json.dump(days, open(f"{OUT}/days.json", "w"), separators=(",", ":"))
    print(json.dumps(beside, indent=1), q, [os.path.getsize(f"{OUT}/{f}") for f in os.listdir(OUT)])


if __name__ == "__main__":
    main()
