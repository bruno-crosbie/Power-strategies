"""Downloads everything the weekly forecast needs into data/. National sources first; a public copy is used when one fails.

  French outage notices   RTE, from the public collection github.com/jms-drn/euro_power_intel
  Norway, Switzerland     NVE, BFE
  Other reservoirs        ENTSO-E stored energy through energy-charts.info (CC BY 4.0)
  Station weather         NOAA GHCN-Daily
"""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

from data import CC, DATA, weather

TMP = DATA / "src"; TMP.mkdir(parents=True, exist_ok=True)
CAP = {"SE": 33.7, "FI": 5.5, "AT": 2.6649, "FR": 3.591, "IT": 6.5263}      # TWh, capacity table of LTBK23/hydro_overview_for_PyPSA-Eur
UA = {"User-Agent": "reservoir-research"}


def get(u, **k):
    for i in range(3):
        try:
            r = requests.get(u, timeout=90, headers=UA, **k)
            if r.ok: return r
        except requests.RequestException: pass
        time.sleep(4 * (i + 1))
    raise RuntimeError("no answer from " + u)


def clone(repo, *paths):
    d = TMP / repo.split("/")[1]
    if not d.exists():
        g = lambda *a: subprocess.run(["git", *a], check=True, capture_output=True, timeout=600)
        g("clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", f"https://github.com/{repo}", str(d)); g("-C", str(d), "sparse-checkout", "set", *paths)
    return d


def notices():
    d = clone("jms-drn/euro_power_intel", "data/nuclear/notices", "data/summary") / "data"
    pd.concat([pd.read_csv(f) for f in sorted(d.glob("nuclear/notices/*/*.csv"))], ignore_index=True).to_parquet(DATA / "notices.parquet")
    (DATA / "fleet.json").write_bytes((d / "nuclear/fleet.json").read_bytes())


def reservoirs():
    c = clone("LTBK23/hydro_overview_for_PyPSA-Eur", "filling_levels/data/raw", "filling_levels/results") / "filling_levels"; used = {}
    old = pd.read_csv(c / "results/hydro_filling_levels.csv", parse_dates=["date"]); rows = [old[old.country.isin(CC)]]
    nve, bfe = pd.read_csv(c / "data/raw/nve_filling_weekly.csv", parse_dates=["date"]), pd.read_csv(c / "data/raw/bfe_filling_weekly.csv", parse_dates=["date"])
    try:
        x = pd.DataFrame(get("https://biapi.nve.no/magasinstatistikk/api/Magasinstatistikk/HentOffentligData").json()).query("omrType == 'NO'")
        nve = pd.DataFrame({"date": pd.to_datetime(x.dato_Id), "fill": x.fyllingsgrad, "stored_TWh": x.fylling_TWh, "capacity_TWh": x.kapasitet_TWh}).sort_values("date"); used["NO"] = "NVE"
    except Exception as e: used["NO"] = f"copy ({type(e).__name__})"
    try:
        x = pd.read_csv("https://www.uvek-gis.admin.ch/BFE/ogd/17/ogd17_fuellungsgrad_speicherseen.csv", parse_dates=["Datum"])
        bfe = pd.DataFrame({"date": x.Datum, "stored_TWh": x.TotalCH_speicherinhalt_gwh / 1e3, "capacity_TWh": x.TotalCH_max_speicherinhalt_gwh / 1e3}); used["CH"] = "BFE"
    except Exception as e: used["CH"] = f"copy ({type(e).__name__})"
    for k, z in (("NO", nve), ("CH", bfe)):
        z = z.assign(country=k, fill=z.stored_TWh / z.capacity_TWh); rows = [r[r.country != k] for r in rows] + [z[z.date >= "2010"]]
    for k, cap in CAP.items():
        try:
            j = get(f"https://energy-charts.info/charts/filling_level/data/{k.lower()}/year_storage.json").json()[0]
            i = pd.to_datetime(j["xAxisValues"], unit="ms") + pd.Timedelta(days=6); z = pd.DataFrame({"date": i.normalize(), "stored_TWh": pd.to_numeric(pd.Series(j["data"]), errors="coerce").values}).dropna()
            ref = rows[0][rows[0].country == k].set_index("date").stored_TWh; m = z.set_index("date").stored_TWh.reindex(ref.index).sub(ref).abs().median()
            assert m < .02 * cap, f"differs from the copy by {m}"
            z = z[z.date > ref.index.max()]; rows.append(z.assign(country=k, fill=z.stored_TWh / cap, capacity_TWh=cap)); used[k] = "energy-charts"
        except Exception as e: used[k] = f"copy ({type(e).__name__}: {str(e)[:60]})"
    nve.to_csv(TMP / "nve.csv", index=False); bfe.to_csv(TMP / "bfe.csv", index=False); pd.concat(rows, ignore_index=True).to_csv(TMP / "levels.csv", index=False)
    from data import levels, long_levels
    lv, cap = levels(TMP / "levels.csv"); lv.to_parquet(DATA / "levels.parquet"); cap.to_csv(DATA / "capacity.csv")
    a, b = long_levels(TMP / "nve.csv", TMP / "bfe.csv"); a.rename("NO").to_frame().to_parquet(DATA / "no_long.parquet"); b.rename("CH").to_frame().to_parquet(DATA / "ch_long.parquet")
    print("reservoir sources", used, "last week", {k: str(lv[k].last_valid_index().date()) for k in CC}); return used


def stations():
    f = TMP / "ghcn"; f.mkdir(exist_ok=True); s = pd.read_csv(Path(__file__).parent / "stations.csv")
    def one(i):
        p = f / f"{i}.csv"
        if not p.exists(): p.write_bytes(get(f"https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/{i}.csv").content)
    with ThreadPoolExecutor(8) as ex: list(ex.map(one, s.id))
    weather(Path(__file__).parent / "stations.csv", f).to_parquet(DATA / "weather.parquet")


if __name__ == "__main__":
    notices(); reservoirs(); stations()
