"""Shared inputs for the analysis: units, market data, running cost, tight days, and the panel for a fuel type."""
import numpy as np
import pandas as pd

from fetch import DATA, HERE, units
from names import owner, station

CO2, CPS, VOM = .184, 18.0, 2.5
# year of first commercial operation, from public station lists; used only to choose the efficiency class
OPENED = {"Glanford Brigg": 1993, "Corby": 1993, "Fawley": 1999, "Great Yarmouth": 2001, "King's Lynn A": 1996, "Peterborough": 1993, "Shoreham": 2000, "Baglan Bay": 2002, "Carrington": 2016,
          "Cottam Development Centre": 1999, "Connah's Quay": 1996, "Coryton": 2001, "Damhead Creek": 2000, "Didcot B": 1998, "Enfield": 1999, "Grain": 2010, "Grangemouth": 2001,
          "Immingham": 2004, "Keadby 1": 1996, "Keadby 2": 2023, "Killingholme": 1993, "Langage": 2010, "Little Barford": 1995, "Medway": 1995, "Marchwood": 2009,
          "Peterhead": 2000, "Pembroke": 2012, "Rocksavage": 1998, "Rye House": 1993, "Saltend": 2000, "Seabank": 1998, "South Humber Bank": 1997, "Spalding": 2004, "Staythorpe": 2010,
          "Sutton Bridge": 1999, "Severn Power": 2010, "West Burton B": 2013, "Fellside": 1995}


def fleet():
    u = units()
    u["station"] = [station(a, b) for a, b in zip(u.u, u.name)]
    u["owner"] = u.party.map(owner)
    y = u.station.map(OPENED)
    u["eff"] = np.select([y < 1998, y < 2008, y < 2019, y >= 2019], [.45, .49, .52, .57], np.nan)
    u.loc[u.kind != "CCGT", "eff"] = np.nan
    return u


def market():
    m = pd.concat([pd.read_parquet(f) for f in sorted((DATA / "market").glob("*.parquet"))]).drop_duplicates(["d", "sp"])
    m["t"] = pd.to_datetime(m.t, utc=True)
    m["uk"] = m.t.dt.tz_convert("Europe/London")
    m["hour"] = m.uk.dt.hour
    g = pd.read_parquet(DATA / "gas.parquet").set_index("day").gas
    days = pd.DatetimeIndex(sorted(pd.to_datetime(m.d.unique())))
    c = pd.read_csv(HERE / "carbon.csv", parse_dates=["date"]).set_index("date").price.sort_index()
    m["gas"] = pd.to_datetime(m.d).map(g.reindex(g.index.union(days)).ffill()).values       # last published price, up to 11 days old at the end
    m["co2"] = pd.to_datetime(m.d).map(c.reindex(c.index.union(days)).ffill()).values + CPS
    m["fuel"] = m.gas + CO2 * m.co2
    m["peak"] = m.hour.between(16, 19)
    pk = m[m.peak].groupby("d").m12.min()
    m["tight"] = m.d.map(pk < 5000).astype(bool)
    mo = m.uk.dt.month
    m["winter"] = np.where(mo.isin([10, 11, 12]), m.uk.dt.year, np.where(mo <= 3, m.uk.dt.year - 1, 0))      # 2024 = winter 2024-25
    return m.reset_index(drop=True)


def panel(us, cols=None):
    fs = sorted((DATA / "panel").glob("*.parquet"))
    p = pd.concat([pd.read_parquet(f, filters=[("u", "in", list(us))], columns=cols) for f in fs], ignore_index=True)
    dup = p.duplicated(["u", "d", "sp"], keep=False)                       # half-hours on a month boundary sit in two files, each partly filled
    return pd.concat([p[~dup], p[dup].groupby(["u", "d", "sp"], as_index=False).first()], ignore_index=True)


def cost(fuel, eff):
    return fuel / eff + VOM
