"""Weekly inputs: reservoirs, station weather by basin, prices, gas and carbon. Sources in README.md."""
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
BASIN = {"NO": ["NO"], "SE": ["SW"], "FI": ["SW"], "CH": ["SZ"], "AT": ["AU"], "FR": ["FR", "SZ"], "IT": ["SZ", "AU"]}   # few French and Italian mountain stations report, so Swiss and Austrian ones stand in
CC = ["NO", "SE", "FI", "CH", "AT", "FR", "IT"]


def levels(src):
    """Share of capacity on each Sunday (Monday readings count as the day before)."""
    d = pd.read_csv(src, parse_dates=["date"])
    out = {}
    for c in CC:
        x = d[d.country == c].drop_duplicates("date").set_index("date")
        s = x.fill.copy(); s.index = s.index - pd.to_timedelta((s.index.dayofweek + 1) % 7, unit="D")
        out[c] = s[~s.index.duplicated(keep="last")]
    f = pd.DataFrame(out).sort_index()
    f = f.reindex(pd.date_range(f.index[0], f.index[-1], freq="7D")).interpolate(limit=2, limit_area="inside")
    return f, d.groupby("country").capacity_TWh.last()[CC]


def long_levels(nve, bfe):
    """Norway from 1995 and Switzerland from 2000, for the normal curve."""
    a, b = pd.read_csv(nve, parse_dates=["date"]).set_index("date").fill, pd.read_csv(bfe, parse_dates=["date"]).set_index("date")
    return a, (b.stored_TWh / b.capacity_TWh)


def weather(stations, folder):
    """Daily basin weather: temperature departure, rain as a share of normal, snow depth as a share of the usual yearly peak."""
    st = pd.read_csv(stations).set_index("id")
    st = st[st.elev >= st.cc.map({"NO": 250, "SW": 250, "SZ": 400, "AU": 400, "FR": 400, "IT": 9999})]
    keep = {}
    for i, r in st.iterrows():
        d = pd.read_csv(Path(folder) / f"{i}.csv", usecols=["DATE", "ELEMENT", "DATA_VALUE", "Q_FLAG"], dtype={"Q_FLAG": str})
        d = d[(d.DATE >= 19940901) & d.Q_FLAG.isna() & d.ELEMENT.isin(["PRCP", "SNWD", "TMAX", "TMIN", "TAVG"])]
        w = d.pivot_table(index="DATE", columns="ELEMENT", values="DATA_VALUE", aggfunc="last")
        w.index = pd.to_datetime(w.index.astype(str))
        keep[i] = (r.cc, w)
    days = pd.date_range("1994-09-01", max(w.index.max() for _, w in keep.values()))
    out = {}
    for cc in ["NO", "SW", "SZ", "AU", "FR"]:
        T, P, S, TN = [], [], [], []
        base = days < "2019"      # normals use years before 2019 only
        for c, w in keep.values():
            if c != cc:
                continue
            w = w.reindex(days); doy = days.dayofyear
            t = w.TAVG if "TAVG" in w and w.TAVG.notna().mean() > .6 else (w.TMAX + w.TMIN) / 2 if {"TMAX", "TMIN"} <= set(w) else None
            if t is not None and t.notna().mean() > .6:
                n = t[base].groupby(doy[base]).mean().rolling(31, center=True, min_periods=1).mean()
                T.append((t - n.reindex(doy).values) / 10); TN.append(n / 10)
            if "PRCP" in w and w.PRCP.notna().mean() > .6:
                P.append(w.PRCP / w.PRCP[base].mean())
            if "SNWD" in w and w.SNWD.notna().mean() > .3:
                s = w.SNWD.interpolate(limit=5); pk = s[base].groupby(days[base].year).max().mean()
                if pk > 200: S.append(s / pk)
        f = lambda z: pd.concat(z, axis=1).mean(axis=1) if z else pd.Series(np.nan, days)
        out[cc] = pd.DataFrame({"t": f(T), "p": f(P), "snow": f(S), "tn": pd.concat(TN, axis=1).mean(axis=1).reindex(days.dayofyear).values if T else np.nan})
        print(cc, "stations: temperature", len(T), "rain", len(P), "snow", len(S), "last day", out[cc].p.last_valid_index().date(), out[cc].snow.last_valid_index() )
    return pd.concat(out, axis=1)


def carbon(uk, a, b):
    """EU carbon, EUR/t. 2019-20: HM Government EU price. May 2021 to 2022: UK price x 1.16. 2023 on: two public EUA copies. The 2020 value is held to November; gaps are filled in a straight line."""
    u = pd.read_csv(uk, parse_dates=["date"]).set_index("date").price
    u = pd.concat([u[:"2020-12"], pd.Series({pd.Timestamp("2020-11-01"): u["2020-01-01"]}), u["2021-05":"2022-11"] * 1.16])
    x = pd.read_csv(a, sep=";", parse_dates=["date"]).set_index("date").eua_price
    y = pd.read_csv(b); y = pd.Series(y.eua_eur.values, pd.to_datetime(y.timestamp, format="%d/%m/%Y %H:%M").dt.normalize()); y = y[~y.index.duplicated(keep="last")]["2026-01":]
    s = pd.concat([u, x, y]).sort_index(); s = s[~s.index.duplicated()]
    return s.reindex(pd.date_range("2019-01-01", "2026-12-31")).interpolate().ffill()


if __name__ == "__main__":
    X = Path("/home/user/ext"); W = Path("/home/user/work"); P = Path("/mnt/project-files"); H = X / "hydro_overview_for_PyPSA-Eur/filling_levels"
    lv, cap = levels(H / "results/hydro_filling_levels.csv"); lv.to_parquet(DATA / "levels.parquet"); cap.to_csv(DATA / "capacity.csv"); print(lv.tail(3), lv.notna().sum().to_dict(), cap.to_dict())
    no, ch = long_levels(H / "data/raw/nve_filling_weekly.csv", H / "data/raw/bfe_filling_weekly.csv"); pd.DataFrame({"NO": no}).to_parquet(DATA / "no_long.parquet"); pd.DataFrame({"CH": ch}).to_parquet(DATA / "ch_long.parquet")
    weather(W / "stations.csv", W / "ghcn").to_parquet(DATA / "weather.parquet")
    e = pd.read_csv(X / "european-electricity-tracker/data/europe_prices.csv", parse_dates=["time_utc"]).set_index("time_utc").tz_convert("Europe/Paris")
    g = pd.read_csv(X / "european-electricity-tracker/data/europe_production.csv", parse_dates=["time_utc"]).set_index("time_utc").tz_convert("Europe/Paris")
    r = e.groupby(e.index.date).mean(); r.index = pd.to_datetime(r.index); r["GB"] = pd.read_parquet(W / "gbspot.parquet").set_index("day").spot
    r.to_parquet(DATA / "price_daily.parquet"); e.to_parquet(DATA / "price_hourly.parquet")
    q = g.groupby(g.index.date).mean(); q.index = pd.to_datetime(q.index); q.to_parquet(DATA / "prod_daily.parquet")
    t = pd.read_csv(P / "bill-split/data/ttf_eur.csv", index_col=0, parse_dates=True).close
    pd.DataFrame({"ttf": t.reindex(pd.date_range("2018-10-01", "2026-12-31")).ffill(), "eua": carbon(P / "plants/carbon.csv", X / "electricity-price-prediction-model/data/eua_prices_complete.csv", X / "bunker_prices_srape/master_eua_prices.csv")}).to_parquet(DATA / "fuel.parquet")
    pd.read_parquet(W / "gbfwd.parquet").to_parquet(DATA / "gbfwd.parquet")
    print(pd.read_parquet(DATA / "fuel.parquet").resample("YS").mean().round(1)); print(r.tail(2).T.head(30))
