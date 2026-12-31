"""Runs the shortage model for 2027 and for the what-if cases, on the same random draws, and writes data/adequacy.json."""
import pandas as pd, numpy as np, json, sys
import adequacy as A
if __name__ == '__main__':
    B = A.build(int(sys.argv[1]) if len(sys.argv) > 1 else 30); pd.to_pickle(B, 'data/adequacy_draws.pkl'); out = {}
    mo = np.repeat(B['days'].month.values, 24); W = dict(B, L=B['L'] + np.where(np.isin(mo, (12, 1, 2)), 8000., 0.))
    for k, (b, kw) in dict(base=(B, {}), load5=(B, dict(load=5e3)), load10=(B, dict(load=1e4)), winter8=(W, {}), nobat=(B, dict(bat=0.)), bat15=(B, dict(bat=1.5)), bat4h=(B, dict(hours=4.)), sun10=(B, dict(solar=1 + 10 / 42.05)), wind10=(B, dict(wind=1 + 10 / 40.82)), gas5=(B, dict(gas=5e3)), lose5=(B, dict(gas=-5e3)), cold0=(B, dict(worst=0.)), cold20=(B, dict(worst=20e3)), cold30=(B, dict(worst=30e3)), noreact=(B, dict(react=False)), load10bat2=(B, dict(load=1e4, bat=2.))).items():
        s = A.stats(b, *A.simulate(b, **kw)); out[k] = s; print(k, {q: round(s[q], 2) for q in ('alert_hours', 'shed_hours', 'any_alert', 'any_shed', 'tight_hours')}, 'by month', np.round(s['month_any'], 3).tolist())
    # the worst week in the base case, for the page
    pk = B['L'].reshape(len(A.YRS), -1, 24).max(2); m = B['days'].month.values
    out['meta'] = dict(years=A.YRS, fleet=A.FLEET, fixed=A.FIXED, checks=B['chk'], peaks=[[float(pk[i, m == k].max()) for k in range(1, 13)] for i in range(len(A.YRS))], plant=[float(np.median(B['A'][:, :, m == k])) for k in range(1, 13)], draws=B['A'].shape[1])
    json.dump(out, open('data/adequacy.json', 'w')); print('Jan', np.round(out['base']['peakday'][0], 3).max(), 'Feb', np.round(out['base']['peakday'][1], 3).max(), 'winter8 Jan', np.round(out['winter8']['peakday'][0], 3), out['base']['by_year'])
