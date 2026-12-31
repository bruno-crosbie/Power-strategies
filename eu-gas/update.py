"""Daily update: add new storage, LNG and pipeline days, extend temperature with GFS, then rebuild the forecast page data."""
import io, time, urllib.request
import numpy as np, pandas as pd
import forecast, gfs
from model import DATA
RAW = "https://raw.githubusercontent.com/"
J, Y = RAW + "jphme/energy-germany/main/data/processed/", RAW + "yieldchaser/Supply-Demand-Flows/main/data/curated/"
PIPES = ["norway", "north_africa", "tap", "russia_nordstream", "russia_other", "russia_turkstream", "ukraine", "uk"]


def get(u):
    for k in range(4):
        try: return io.BytesIO(urllib.request.urlopen(u, timeout=60).read())
        except Exception as e: err = e; time.sleep(3 * (k + 1))
    raise SystemExit(f"{u}: {err}")


def main():
    d = pd.read_csv(DATA / "daily.csv", parse_dates=["day"]).set_index("day")
    s = pd.read_csv(get(J + "agsi_eu_daily.csv"), parse_dates=["date"]).set_index("date"); l = pd.read_csv(get(J + "alsi_eu_daily.csv"), parse_dates=["date"]).set_index("date")
    e = pd.read_parquet(get(Y + "entsog.parquet")).pivot_table(index="period", columns="series_id", values="value") / 1e3
    e.index = pd.to_datetime(e.index); e.columns = [c.replace("entsog_route_", "") for c in e.columns]
    n = pd.DataFrame({"storage": s.gas_in_storage_twh, "capacity": s.working_gas_volume_twh, "draw": s.net_withdrawal_gwh_d / 1e3, "lng": l.sendout_gwh_d / 1e3, "lng_tank": l.lng_inventory_gwh / 1e3}).join(e[PIPES].ffill(limit=2))
    n = n[n.index > d.index[-1] - pd.Timedelta(days=60)].dropna(subset=["storage", "lng"])   # the last two months are often revised
    if not len(n): raise SystemExit("no storage data")
    bad = (n.storage.diff().abs() > 25) | ~n.storage.between(0, n.capacity) | ~n.lng.between(0, 10)
    if bad.any(): raise SystemExit(f"implausible values on {list(n.index[bad].date)}")
    d = d.reindex(d.index.union(n.index)); d.loc[n.index, n.columns] = n.round(4)
    if (d.index[-1] - d.index[0]).days + 1 != len(d): raise SystemExit("missing days")
    f = gfs.update(DATA, d.index[-1]); one = f[f.run == f.day].set_index("day").temp
    d["temp"] = d.temp.fillna(one); d["wind"] = d.wind.fillna(d.wind.groupby(d.index.month).transform("mean"))
    if d.temp.isna().any(): raise SystemExit(f"no temperature for {list(d.index[d.temp.isna()].date)}")
    d.to_csv(DATA / "daily.csv", index_label="day")
    c = pd.read_parquet(get(Y + "gie_agsi.parquet")); c = c[c.series_id.str.endswith("full_pct")].pivot_table(index="period", columns="region", values="value"); c.columns = c.columns.str.upper()
    c.to_csv(DATA / "countries.csv", index_label="day")
    forecast.main()


if __name__ == "__main__": main()
