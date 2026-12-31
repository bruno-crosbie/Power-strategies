"""Station output in the model against official hourly output: Belgium from Elia (ods201), Germany from SMARD.

Written after the test. Neither source is used in the model or the fit. Downloads about 15 MB in 30 s.

  python official.py
"""
import io
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
SMARD, FUEL = "https://www.smard.de/app/chart_data", {"gas": 4071, "hard coal": 4069, "lignite": 1223}


def get(url):
    for k in range(3):
        try:
            return urllib.request.urlopen(url, timeout=90).read()
        except OSError:
            if k == 2:
                raise


def germany(first):
    jobs = [(n, i, t) for n, i in FUEL.items() for t in json.loads(get(f"{SMARD}/{i}/DE/index_hour.json"))["timestamps"] if t >= first.timestamp() * 1e3 - 7 * 864e5]
    with ThreadPoolExecutor(6) as p:
        got = list(p.map(lambda j: (j[0], json.loads(get(f"{SMARD}/{j[1]}/DE/{j[1]}_DE_hour_{j[2]}.json"))["series"]), jobs))
    return {n: pd.Series({pd.Timestamp(t, unit="ms", tz="UTC"): v for m, s in got if m == n for t, v in s if v is not None}, dtype=float) / 1e3 for n in FUEL}


def belgium(first):
    q = dict(select="datetime,fueltypeentsoe,generatedpower", where=f'fueltypeentsoe in ("Nuclear","Fossil Gas") and datetime>="{first:%Y-%m-%d}"')
    b = pd.read_csv(io.BytesIO(get("https://opendata.elia.be/api/explore/v2.1/catalog/datasets/ods201/exports/csv?" + urllib.parse.urlencode(q))), sep=";", encoding="utf-8-sig")
    b.index = pd.to_datetime(b.datetime, utc=True)
    return b.pivot_table(index=b.index, columns="fueltypeentsoe", values="generatedpower").resample("h").mean() / 1e3


def main():
    f, x = pd.read_parquet(ROOT / "data" / "test.parquet"), pd.read_parquet(ROOT / "data" / "table.parquet")
    de, be = germany(f.index[0]), belgium(f.index[0])
    pairs = {"Belgium, gas": (f.BE_gas, be["Fossil Gas"]), "Belgium, nuclear": (x.BE_nuc, be["Nuclear"]), "Germany, gas": (f.DE_gas, de["gas"]),
             "Germany, hard coal": (f.DE_coal, de["hard coal"]), "Germany, lignite": (f.DE_lignite, de["lignite"])}
    out = {}
    for n, (m, r) in pairs.items():
        j = pd.DataFrame({"model": m.reindex(f.index), "real": r.reindex(f.index)}).dropna()
        g = j.groupby(j.index.strftime("%Y-%m")).mean().round(2)
        out[n] = dict(years={str(y): dict(model=round(k.model.mean(), 2), real=round(k.real.mean(), 2), corr=round(k.corr().iloc[0, 1], 2)) for y, k in j.groupby(j.index.year)},
                      month=g.index.tolist(), model=g.model.tolist(), real=g.real.tolist())
        print(n, len(j), out[n]["years"])
    for p in (ROOT / "results", ROOT.parent / "docs" / "europe-model" / "data"):
        (p / "official.json").write_text(json.dumps(out))


if __name__ == "__main__":
    main()
