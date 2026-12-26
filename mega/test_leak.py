"""Scrambles everything that happens after a decision and checks that the decision does not move. Also checks profit and position rule by hand."""
import numpy as np, pandas as pd
import model as M, study as T, table as B

OUT = ["sip", "mid", "niv", "nimp", "gas", "windo", "dem"]


def main():
    H = T.table(); H = H[H.dd <= "2024-06-30"]
    rng = np.random.default_rng(0)
    c = dict(s1=(), s2=(), gain=False, full=5, memory="mix", adapt=365)
    for day in ("2023-03-26", "2024-01-17", "2024-06-05"):                      # the first is a clock change
        d = pd.Timestamp(day); m = d.replace(day=1)
        a_cut, b_cut, _ = B.cuts(H)
        def run(J):
            D = M.stage1(J, m, d)
            X, lev = M.inputs2(J)
            e = M.mix(J, [M.ridge(J, X, lev, m - pd.DateOffset(months=4), d, k) for k in (365, 730, 1500)], lev)
            return D, e
        D0, e0 = run(H)
        at = D0["ix"][D0["aux"].index.isin(H.index[H.dd == d])]
        J = H.copy()
        k = H.index[H.dd == d][0]
        late = J.index >= a_cut[H.index.get_loc(k)] - pd.Timedelta(minutes=75)  # auction morning
        for x in OUT:
            J.loc[late, x] = rng.permutation(J.loc[late, x].to_numpy()) * 1.3 + 11
        J.loc[J.dd >= d, "da"] = rng.permutation(J.loc[J.dd >= d, "da"].to_numpy()) * 1.3 + 7
        D1, _ = run(J)
        i = D0["ix"].get_indexer(at)
        assert np.abs(D0["P"][i] - D1["P"][i]).max() < 1e-4, day
        for h in (3, 13, 20):                                                    # one hour at a time for the revision
            t = H.index[H.dd == d][h]
            J = H.copy()
            late = J.index >= b_cut[H.index.get_loc(t)] - pd.Timedelta(minutes=75)
            for x in OUT:
                J.loc[late, x] = rng.permutation(J.loc[late, x].to_numpy()) * 1.3 + 11
            X, lev = M.inputs2(J)
            e1 = M.mix(J, [M.ridge(J, X, lev, m - pd.DateOffset(months=4), d, k) for k in (365, 730, 1500)], lev)
            assert abs(e1[t] - e0[t]) < 1e-6, (day, h, e1[t], e0[t])
        print(day, "no later value used")
    s = lambda x: pd.Series(np.atleast_1d(np.asarray(x, float)))
    assert M.join(s(1), s(0), 5, s(1))[0] == .2 and M.join(s(0), s(.9), 5, s(1))[0] == 0 and M.join(s(-1), s(20), 5, s(1))[0] == 1 and M.join(s(.4), s(np.nan), 5, s(1))[0] == .4
    P = pd.DataFrame({"dd": [pd.Timestamp("2024-01-01")], "sipf": [100.], "mid": [90.], "da": [80.], "niv0": [500.], "niv1": [500.]})
    o = M.profit(P, s(1), s(-1), 1)
    assert abs(o.net[0] - (20 - 20 - .5 - 2)) < 1e-9                              # bought at 80, sold 2 at 90, bought 1 back at 100
    print("rules and profit agree with hand sums")


if __name__ == "__main__":
    main()
