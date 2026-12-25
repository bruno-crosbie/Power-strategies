"""Downloads for the French nuclear and river heat study: python data.py (writes to data/, git-ignored).

Nuclear output     RTE eCO2mix by region, half-hourly, reduced to a daily evening average (ODRE).
Air temperature    daily regional mean (ODRE), from 2016. River temperature records are too patchy to use.
River flow         Garonne at Lamagistere, just below the Golfech plant, daily mean (Hub'Eau).
GB prices          N2EX day-ahead (NESO, from Sep 2021) and Elexon market index.
"""
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).resolve().parent / "data"
ODRE = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets"
FLOW = "https://hubeau.eaufrance.fr/api/v2/hydrometrie/obs_elab"
ELEXON = "https://data.elexon.co.uk/bmrs/api/v1/datasets/MID"
N2EX = "https://api.neso.energy/datastore/dump/4f27eea5-7038-4f73-9740-e3e4ad47c26a"
REGIONS = {84: "rhone", 76: "garonne", 24: "loire", 44: "northeast", 28: "normandy", 32: "gravelines", 75: "southwest"}


def get(url, **p):
    for _ in range(4):
        r = requests.get(url, params=p, timeout=200)
        if r.ok:
            return r
    r.raise_for_status()


def nuclear():
    # Evening half-hours (19:00 to 23:30): reactors also turn down around midday when solar is high, which is not river heat.
    r = get(f"{ODRE}/eco2mix-regional-cons-def/exports/csv", select="date,code_insee_region,avg(nucleaire) as mw",
            where="nucleaire is not null and heure in ('19:00','19:30','20:00','20:30','21:00','21:30','22:00','22:30','23:00','23:30')",
            group_by="date,code_insee_region")
    d = pd.read_csv(io.StringIO(r.content.decode("utf-8-sig")), sep=";")
    d = d[d.code_insee_region.astype(int).isin(REGIONS)]
    out = d.assign(region=d.code_insee_region.astype(int).map(REGIONS), date=pd.to_datetime(d.date)).pivot(index="date", columns="region", values="mw")
    out.to_pickle(DATA / "nuclear.pkl"); return out


def weather():
    d = pd.read_csv(io.StringIO(get(f"{ODRE}/temperature-quotidienne-regionale/exports/csv").content.decode("utf-8-sig")), sep=";")
    out = d.assign(date=pd.to_datetime(d.date)).pivot_table(index="date", columns="code_insee_region", values="tmoy")[[84, 76]]
    out.columns = ["t_rhone", "t_garonne"]
    x = get(FLOW, code_entite="O614001001", date_debut_obs_elab="2015-01-01", grandeur_hydro_elab="QmnJ", size=20000).json()["data"]
    q = pd.Series({pd.Timestamp(a["date_obs_elab"]): a["resultat_obs_elab"] for a in x}, dtype=float) / 1000   # l/s to m3/s
    out = out.join(q[q > 0].rename("q_garonne"), how="left").sort_index()
    out.to_pickle(DATA / "weather.pkl"); return out


def prices():
    wk = pd.date_range("2021-09-20", "2026-12-20", freq="7D")
    f = lambda a: get(ELEXON, **{"from": f"{a:%Y-%m-%d}T00:00Z", "to": f"{a + pd.Timedelta(days=7):%Y-%m-%d}T00:00Z", "dataProviders": "APXMIDP"}).json()["data"]
    with ThreadPoolExecutor(8) as ex:
        m = pd.DataFrame(sum(ex.map(f, wk), []))
    m = m[m.volume > 0].drop_duplicates("startTime"); m = m.set_index(pd.to_datetime(m.startTime, utc=True)).price.astype(float)
    d = pd.read_csv(io.StringIO(get(N2EX).text)); d.index = pd.to_datetime(d.Date.astype(str).str[:10] + " " + d["Delivery Period"].str[:5], utc=True)
    d = d[~d.index.duplicated()].Price.astype(float)
    h = pd.DataFrame({"mid": m.resample("1h").mean(), "da": d}).dropna()
    out = h.groupby(h.index.tz_convert("Europe/London").tz_localize(None).normalize()).mean()
    out.to_pickle(DATA / "prices.pkl"); return out


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as ex:
        for n, x in zip(("nuclear", "weather", "prices"), ex.map(lambda f: f(), (nuclear, weather, prices))):
            print(n, x.shape, x.index.min().date(), x.index.max().date(), "\n", x.tail(2))
