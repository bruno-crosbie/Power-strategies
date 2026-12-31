"""After the test: where tight hours fell, results before and after the December 2025 market change. Writes data/results.json and data/scored.parquet"""
import json, pandas as pd, numpy as np
from score import tab, walk, report, trade
d = tab('data/run.parquet', '2026-12-27 05:00'); K = walk(d, '2025-07-01', '2026-12-26'); K['blend'] = (K['rt_trees_stack'] + K['stack']) / 2; V = walk(d[d.date < '2025-07-01'], '2024-10-01', '2025-06-30'); V['blend'] = (V['rt_trees_stack'] + V['stack']) / 2
c = pd.Timestamp('2025-12-05'); R = dict(test=report(K), before=report(K[K.date < c]), after=report(K[K.date >= c]), dev=report(V)); R['trade'] = {n: [trade(K, 'blend', 10., x) for x in (0., 1., 2., 3.)] for n in ('all',)}; R['trade']['before'] = trade(K[K.date < c], 'blend', 10.); R['trade']['after'] = trade(K[K.date >= c], 'blend', 10.); R['trade']['dev'] = trade(V, 'blend', 10.)
R['explain_test'], R['explain_dev'] = json.load(open('data/ex_test.json')), json.load(open('data/ex_dev.json')); json.dump(R, open('data/results.json', 'w'), indent=1, default=float); pd.concat([V, K]).to_parquet('data/scored.parquet')
if __name__ == '__main__':
    K['m'] = K.date.dt.to_period('M'); print(K.groupby('m').agg(da=('da', 'mean'), stack=('stack', 'mean'), rt=('rt', 'mean'), n100=('rt', lambda x: (x > 100).sum()), n200=('rt', lambda x: (x > 200).sum()), p100=('p100', 'sum'), s100=('s100', 'sum'), nlmax=('nl', 'max'), mae=('stack', lambda x: (x - K.da[x.index]).abs().mean())).round(1)); print(K[K.rt > 100].h.value_counts().sort_index().to_dict()); print(K[K.rt > 100].groupby('date').rt.agg(['size', 'max']).sort_values('max').tail(12))
    print(K[K.rt > 100][['nl', 'room', 'p0', 'mean', 'da', 'therm']].describe().round(0)); print({k: v for k, v in R['trade'].items()})
