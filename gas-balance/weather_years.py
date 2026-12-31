"""Daily British temperature since 1975 from ten NOAA GHCN-Daily stations, so this winter can be run against past winters.    python weather_years.py"""
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

RAW = Path(__file__).resolve().parent / "data" / "raw"
# Oxford, Camborne, Waddington, Bradford, Edinburgh, Essex, Sheffield, Wiltshire, Lancashire, west Scotland
SITES = ["UK000056225", "UK000003808", "UK000003377", "UKE00105903", "UKE00105888", "UKE00105900", "UKE00105904", "UKE00102158", "UKE00105862", "UKE00105856"]


def one(s):
    r = requests.get(f"https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/{s}.csv", timeout=120)
    x = pd.read_csv(io.BytesIO(r.content), header=0, names=["id", "date", "k", "v", "m", "q", "s", "t"], dtype=str)
    x = x[x.k.isin(["TMAX", "TMIN"]) & x.q.isna() & (x.date >= "19750101")]
    x = x.assign(day=pd.to_datetime(x.date), v=x.v.astype(float) / 10).pivot_table(index="day", columns="k", values="v")
    return x.dropna().mean(axis=1).rename(s)


def temperatures():
    with ThreadPoolExecutor(5) as ex:
        w = pd.concat(ex.map(one, SITES), axis=1).asfreq("D")
    # fill a missing station from the others: each station is written as national mean plus its own seasonal gap
    gap = w.sub(w.mean(axis=1), axis=0)
    gap = gap.groupby(w.index.month).transform("mean")
    t = w.sub(gap).mean(axis=1)
    return pd.DataFrame({"temp": t, "stations": w.notna().sum(axis=1)})


if __name__ == "__main__":
    t = temperatures()
    t.to_parquet(RAW / "temperature_years.parquet")
    print(t.shape, t.index.max().date(), "days without data:", int(t.temp.isna().sum()), "station counts:", t.stations.groupby(t.index.year).mean().round(1).iloc[::5].to_dict())
    e = pd.read_parquet(RAW / "temp.parquet").temperature
    j = pd.concat([t.temp, e], axis=1).dropna()
    print("against Elexon's national temperature: correlation", round(np.corrcoef(j.T)[0, 1], 3), "mean gap", round((j.temp - j.temperature).mean(), 2), len(j))
    print("coldest 7-day means:", t.temp.rolling(7).mean().sort_values().iloc[:300:30].round(1).to_dict())
