"""Download the raw data for the five ideas into a cache folder: python pull.py CACHE_DIR

Frequency is reduced to one row per half-hour as it arrives (mean deviation from 50 Hz and sample count).
"""
import io, json, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
EL = "https://data.elexon.co.uk/bmrs/api/v1"
NESO = "https://api.neso.energy"
END = pd.Timestamp("2026-12-25", tz="UTC")


def get(url, tries=6):
    for k in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=90) as r:
                return r.read()
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2 ** k)


def windows(start, days):
    t = pd.Timestamp(start, tz="UTC")
    while t < END:
        yield t, min(t + pd.Timedelta(days=days), END)
        t += pd.Timedelta(days=days)


def frequency(w):
    d = json.loads(get(f"{EL}/system/frequency?from={w[0]:%Y-%m-%dT%H:%MZ}&to={w[1]:%Y-%m-%dT%H:%MZ}&format=json"))["data"]
    if not d:
        return pd.DataFrame()
    d = pd.DataFrame(d).drop_duplicates("measurementTime")
    d["t"] = pd.to_datetime(d.measurementTime, utc=True).dt.floor("30min")
    d["dev"] = d.frequency.astype(float) - 50
    d = d[d.dev.abs() < 1]                    # the feed carries zero readings when a meter drops out
    return d.groupby("t").dev.agg(["mean", "count"]).reset_index()


def mid(w):
    d = json.loads(get(f"{EL}/balancing/pricing/market-index?from={w[0]:%Y-%m-%dT%H:%MZ}&to={w[1]:%Y-%m-%dT%H:%MZ}&dataProviders=APXMIDP&format=json"))["data"]
    return pd.DataFrame(d)


def sip(day):
    return pd.DataFrame(json.loads(get(f"{EL}/balancing/settlement/system-prices/{day:%Y-%m-%d}?format=json"))["data"])


def fuel(w):
    a, b = w
    d = json.loads(get(f"{EL}/datasets/FUELHH/stream?settlementDateFrom={a:%Y-%m-%d}&settlementDateTo={b:%Y-%m-%d}"))
    return pd.DataFrame(d)[["startTime", "publishTime", "fuelType", "generation"]]


def neso(rid):
    return pd.read_csv(io.BytesIO(get(f"{NESO}/datastore/dump/{rid}")))


def day_ahead():
    d = pd.read_csv(io.BytesIO(get(f"{NESO}/datastore/dump/4f27eea5-7038-4f73-9740-e3e4ad47c26a")))
    d["t"] = pd.to_datetime(d.Date + " " + d["Delivery Period"].str[:5], utc=True)
    return d[["t", "Price"]].rename(columns={"Price": "da"}).drop_duplicates("t")


def save(name, parts):
    d = pd.concat(parts, ignore_index=True)
    d.to_parquet(OUT / f"{name}.parquet")
    print(name, len(d), flush=True)


if __name__ == "__main__":
    what = sys.argv[2:] or ["prices", "freq", "fuel", "reserve"]
    with ThreadPoolExecutor(6) as ex:
        if "prices" in what:
            save("da", [day_ahead()])
            save("mid", ex.map(mid, windows("2021-09-01", 7)))
            save("sip", ex.map(sip, pd.date_range("2021-09-01", "2026-12-24")))
        if "freq" in what:
            save("freq", ex.map(frequency, windows("2021-09-01", 7)))
        if "fuel" in what:
            save("fuel", ex.map(fuel, windows("2021-09-01", 7)))
        if "reserve" in what:
            ids = ["1b3f2ee1-74a0-4939-a5a3-f01f19e663e4", "be55ee51-b79e-47da-b71e-a0f8865d9d66",
                   "596f29ac-0387-4ba4-a6d3-95c243140707"]
            r = pd.concat(ex.map(neso, ids), ignore_index=True)
            save("reserve", [r[r.auctionProduct.isin(["PBR", "NBR"])]])
