"""Join public copies of GIE, ENTSOG, Open-Meteo and GFS data into one daily table (TWh per day)."""
import sys
from pathlib import Path
import pandas as pd
RAW = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/user")
EXT, OUT = RAW / "ext", Path(__file__).parent / "data"
PIPES = ["norway", "north_africa", "tap", "russia_nordstream", "russia_other", "russia_turkstream", "ukraine", "uk"]


def day(path, col):
    return pd.read_csv(path, parse_dates=[col]).set_index(col)


def main():
    p = EXT / "jphme/energy-germany/data/processed"
    s, l = day(p / "agsi_eu_daily.csv", "date"), day(p / "alsi_eu_daily.csv", "date")
    w = day(EXT / "jacksonfraser-aero/eu-gas-balance/tests/fixtures/europe/weather.csv", "day")
    e = pd.read_parquet(EXT / "yieldchaser/sdf/data/curated/entsog.parquet")
    e = e.pivot_table(index="period", columns="series_id", values="value") / 1e3
    e.index = pd.to_datetime(e.index)
    e.columns = [c.replace("entsog_", "").replace("route_", "") for c in e.columns]
    d = pd.DataFrame({"storage": s.gas_in_storage_twh, "capacity": s.working_gas_volume_twh, "draw": s.net_withdrawal_gwh_d / 1e3,
                      "lng": l.sendout_gwh_d / 1e3, "lng_tank": l.lng_inventory_gwh / 1e3, "temp": w.temp_c, "wind": w.wind_max_kmh})
    d = d.join(e[PIPES].ffill(limit=2))
    # GFS temperatures at the same cities, weighted by storage capacity, then fitted to the Open-Meteo index on the overlap
    g = pd.concat([pd.read_csv(f) for f in sorted((RAW / "raw/gfs").glob("*.csv"))]).drop_duplicates(["run", "f"])
    a = pd.read_parquet(EXT / "yieldchaser/sdf/data/curated/gie_agsi.parquet")
    a = a[a.period == a.period.max()]
    cap = {r: (x[x.series_id.str.endswith("gas_in_storage")].value.iloc[0] / x[x.series_id.str.endswith("full_pct")].value.iloc[0] * 100)
           for r, x in a.groupby("region") if r != "EU"}
    cap = {k.upper(): v for k, v in cap.items() if v == v} | {"SK": 37.0, "RO": 33.0, "LV": 24.0}
    n = pd.Series({c: sum(k[:2] == c[:2] for k in g.columns[2:]) for c in g.columns[2:]})
    wt = pd.Series({c: cap.get(c[:2], 0) / n[c] for c in g.columns[2:]}); wt /= wt.sum()
    g["temp"] = g[wt.index] @ wt
    g["day"] = pd.to_datetime(g.run.astype(str)) + pd.to_timedelta((g.f - 1) // 24, unit="D")
    g["run"] = pd.to_datetime(g.run.astype(str))
    f = g.groupby(["run", "day"]).temp.agg(["mean", "size"]).query("size==4")["mean"].reset_index()
    one = f[f.run == f.day].set_index("day")["mean"]
    both = pd.concat([one, d.temp], axis=1, keys=["g", "o"]).dropna()
    b = both.cov().iloc[0, 1] / both.g.var(); c0 = both.o.mean() - b * both.g.mean()
    print("GFS fit: slope %.5f, offset %.5f, error %.2f C, n %d" % (b, c0, (both.o - b * both.g - c0).std(), len(both)))
    f["temp"] = (c0 + b * f["mean"]).round(3)
    d["temp"] = d.temp.fillna((c0 + b * one).round(3)); d["wind"] = d.wind.where(d.wind.notna(), d.wind[d.index.month == 12].mean())
    d.loc["1991":].round(4).to_csv(OUT / "daily.csv", index_label="day")
    f[["run", "day", "temp"]].to_csv(OUT / "gfs_forecasts.csv", index=False)
    print(d.tail(3).T)


if __name__ == "__main__":
    main()
