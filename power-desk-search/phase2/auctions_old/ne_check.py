"""file checks before the older-year score: ranges, joins and equality with the frozen loader. No profit is computed."""
import ne_old as N, pandas as pd, numpy as np
S = N.S
D = N.OldData("2020-12-31"); F = S.Data(N.NEW, "2020-12-31")
i = F.price.index; a = D.price.loc[i].reindex(columns=F.price.columns); print("price table equal to frozen loader:", np.nanmax(np.abs(a.values - F.price.values)), (a.isna() != F.price.isna()).values.sum())
i = F.month.index; a = D.month.loc[i].reindex(columns=F.month.columns); print("month table equal:", np.nanmax(np.abs(a.values - F.month.values)))
print("months of payout data:", min(D.full), max(D.full), len(D.full), "gaps:", pd.period_range(min(D.full), max(D.full), freq="M").difference(list(D.full)))
print("first daily file", D.daily["ONPEAK"].index.min(), "awards", len(D.awards), "prices months", D.price.index.get_level_values(0).nunique())
k = [x for x in D.dmonth.index if x in D.rep.index and x[0].year in (2016, 2017, 2018)]; c = D.dmonth.columns.intersection(D.rep.columns)
h = np.array([S._hours(*x) for x in k])[:, None]; e = (D.rep.loc[k, c].values - D.dmonth.loc[k, c].values) / h
print("report x hours minus daily sums, $/MWh: median abs", np.nanmedian(np.abs(e)), "99.9%", np.nanquantile(np.abs(e), .999), "max", np.nanmax(np.abs(e)), "n", np.isfinite(e).sum())
w = np.unravel_index(np.nanargmax(np.abs(e)), e.shape); print("largest at", k[w[0]], c[w[1]])
u = D.awards[D.awards.bs == "BUY"]; m = D.month.columns; print("award nodes with payout data by year:", u.assign(ok=u.src.isin(m) & u.snk.isin(m)).groupby(u.am.dt.year).ok.mean().round(3).to_dict())
q = D.price.groupby(level=0).count().iloc[:, 0]; n = D.price.notna().sum(axis=1).groupby(level=0).max(); print("priced nodes, Jan 2019:", n[pd.Period("2019-01")], "Feb 2019:", n[pd.Period("2019-02")])
x = D.month.stack(); print("node month sums range $/MW:", x.min(), x.max(), "by year abs median", x.abs().groupby(x.index.get_level_values(0).year).median().round(1).to_dict())
