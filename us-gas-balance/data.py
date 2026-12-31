"""Downloads and shapes every input of the US gas balance. All sources are free US government files."""
import io
import json
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter

HERE = Path(__file__).resolve().parent
CACHE = HERE / "data" / "cache"            # not committed
BASE_F65 = 18.333
STATES = ("AL AZ AR CA CO CT DE FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX "
          "UT VT VA WA WV WI WY").split()
NATIONAL = {"dry": "N9070US2", "marketed": "N9050US2", "total": "N9140US2", "res": "N3010US2", "com": "N3020US2", "ind": "N3035US2",
            "power": "N3045US2", "vehicle": "N3025US2", "lease": "N9160US2", "pipe": "N9170US2", "lng": "N9133US2", "imports": "N9100US2",
            "imp_ca": "N9102CN2", "exp_mx": "N9132MX2", "exp_ca": "N9132CN2", "exp_pipe": "N9132US2", "withdrawal": "N5070US2"}
STEO_ROWS = {"dry": "NGPRPUS", "lng": "NGEXPUS_LNG", "total": "NGTCPUS", "res": "NGRCPUS", "com": "NGCCPUS", "ind": "NGINX", "power": "NGEPCON",
             "lease": "NGLPPUS", "pipe": "NGACPUS", "balancing": "BALIT", "storage": "NGWGPUS", "withdrawal": "NGNWPUS", "exp_pipe": "NGEXPUS_PIPE",
             "imp_pipe": "NGIMPUS_PIPE", "net_imports": "NGNIPUS", "price": "NGHHUUS", "marketed": "NGMPPUS"}
NCLIM = "https://noaa-nclimgrid-daily-pds.s3.amazonaws.com/"
GRID = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_{y}_{h}.csv"
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()

http = requests.Session()
http.mount("https://", HTTPAdapter(pool_maxsize=16, max_retries=4))


def get(url, missing_ok=False):
    r = http.get(url, timeout=600)
    if missing_ok and r.status_code == 404:
        return None
    r.raise_for_status()
    return r.content


# ---------- monthly gas data ----------
def bulk():
    """EIA natural gas bulk file: {series id: {month or week: value}}."""
    z = zipfile.ZipFile(io.BytesIO(get("https://www.eia.gov/opendata/bulk/NG.zip")))
    out = {}
    with z.open(z.namelist()[0]) as f:
        for line in f:
            d = json.loads(line)
            if "series_id" in d:
                out[d["series_id"]] = d
    return out


def monthly(b, key, per_day=True):
    """One monthly series in Bcf/d (or Bcf when per_day is False)."""
    d = b.get(f"NG.{key}.M")
    if d is None:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    s = pd.Series({pd.Timestamp(int(p[:4]), int(p[4:6]), 1): v for p, v in d["data"] if v not in (None, "")}).astype(float).sort_index() / 1000
    return s / s.index.days_in_month if per_day else s


def national(b):
    m = pd.DataFrame({k: monthly(b, v) for k, v in NATIONAL.items()})["2005":]
    m["working_gas"] = monthly(b, "N5020US2", per_day=False)
    m["net_mx"] = m.exp_mx
    m["net_ca"] = m.imp_ca - m.exp_ca
    m["other_imports"] = m.imports - m.imp_ca
    # what is left over once every measured flow is counted, including supplemental gas (about 0.3 Bcf/d)
    m["balancing"] = m.total - (m.dry + m.imports - m.lng - m.exp_pipe + m.withdrawal)
    return m


def by_state(b, code):
    """Monthly state series, Bcf/d: 3010 residential, 3020 commercial, 3035 industrial, 3045 power, 9050 marketed production."""
    return pd.DataFrame({s: monthly(b, f"N{code}{s}2") for s in STATES})


TERMINALS = {"Sabine Pass": "YSPL", "Corpus Christi": "YCRP", "Cameron": "YCAM", "Freeport": "YFPT", "Calcasieu Pass": "YCCPL",
             "Plaquemines": "YPLAQ", "Cove Point": "YCPT", "Elba Island": "YELBA", "Golden Pass": "YGPT"}


def lng_terminals(b):
    """LNG exports by terminal, Bcf/d."""
    return pd.DataFrame({k: monthly(b, f"NGM_EPG0_ENG_{v}-Z00_MMCF") for k, v in TERMINALS.items()})["2016":].fillna(0)


def weekly_storage(b):
    ids = {"us": "SWO_R48", "east": "SWO_R31", "midwest": "SWO_R32", "south_central": "SWO_R33", "mountain": "SWO_R34", "pacific": "SWO_R35",
           "salt": "SSO_R33", "nonsalt": "SNO_R33"}
    return pd.DataFrame({k: pd.Series({pd.Timestamp(p): float(v) for p, v in b[f"NG.NW2_EPG0_{i}_BCF.W"]["data"]}) for k, i in ids.items()}).sort_index()


# ---------- weather ----------
def keys(prefix):
    out, token = [], ""
    while True:
        t = get(f"{NCLIM}?list-type=2&prefix={prefix}{token}").decode()
        out += re.findall("<Key>(.*?)</Key>", t)
        m = re.search("<NextContinuationToken>(.*?)<", t)
        if not m:
            return out
        token = "&continuation-token=" + requests.utils.quote(m[1], safe="")


FULL_NAMES = {      # the recent files spell these ten out; the older files shorten them
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND",
    "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "West Virginia": "WV"}


STATE_NAMES = [s.replace("_", " ") for s in (
    "Alabama Arizona Arkansas California Colorado Connecticut Delaware Florida Georgia Idaho Illinois Indiana Iowa Kansas "
    "Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana Nebraska Nevada "
    "New_Hampshire New_Jersey New_Mexico New_York North_Carolina North_Dakota Ohio Oklahoma Oregon Pennsylvania Rhode_Island "
    "South_Carolina South_Dakota Tennessee Texas Utah Vermont Virginia Washington West_Virginia Wisconsin Wyoming ").split()]


def recent_files(start, code):
    """The same series from the monthly files that NOAA updates every few days."""
    first = pd.Timestamp(start + "-01")
    recent = {}
    for year in range(first.year, pd.Timestamp.now().year + 1):
        for k in keys(f"access/averages/{year}/"):
            m = re.search(r"(tavg|tmin)-(\d{6})-ste-(scaled|prelim)", k)
            if m and pd.Timestamp(m[2] + "01") > first - pd.Timedelta(days=1) and (m[3] == "scaled" or m.groups()[:2] not in recent):
                recent[m.groups()[:2]] = k
    rows = []
    for (var, month), k in recent.items():
        for r in pd.read_csv(io.BytesIO(get(NCLIM + k)), header=None).itertuples(index=False):
            rows += [(code.get(r[2].strip(), r[2].strip()), pd.Timestamp(month + "01") + pd.Timedelta(days=i), var, r[6 + i])
                     for i in range(pd.Timestamp(month + "01").days_in_month)]
    new = pd.DataFrame(rows, columns=["st", "date", "var", "x"])
    return new


def recent_temps(start):
    names = dict(zip(STATE_NAMES, STATES)) | FULL_NAMES
    new = recent_files(start, names)
    pick = [new[new["var"] == v].pivot(index="date", columns="st", values="x") for v in ("tavg", "tmin")]
    return [p.where(p > -60).reindex(columns=STATES).dropna(how="all") for p in pick]


def state_temps(start="1994-01", codes=False):
    """Daily mean and minimum temperature by state (C), NOAA nClimGrid-Daily. One to two weeks behind.
    With `codes`, only the recent file set is read, for months from `start`."""
    if codes:
        return recent_temps(start)
    best = {}
    for k in keys("EpiNOAA/v1-0-0/csv/ste/"):
        m = re.search(r"/(\d{4})(\d{2})-(scaled|prelim)", k)
        if f"{m[1]}-{m[2]}" >= start and (m[3] == "scaled" or (m[1], m[2]) not in best):
            best[m[1], m[2]] = k

    def old(k):
        return pd.read_csv(io.BytesIO(get(NCLIM + k)), skipinitialspace=True)[["state_name", "postal_code", "date", "tavg", "tmin"]]
    with ThreadPoolExecutor(16) as pool:
        hist = pd.concat(pool.map(old, best.values()))
    code = dict(zip(hist.state_name, hist.postal_code)) | FULL_NAMES
    hist["date"] = pd.to_datetime(hist.date)
    last = pd.Timestamp(int(max(best)[0]), int(max(best)[1]), 1)
    new = recent_files(last.strftime("%Y-%m"), code)
    out = []
    for var in ("tavg", "tmin"):
        a = hist.pivot_table(index="date", columns="postal_code", values=var)
        c = new[new["var"] == var].pivot(index="date", columns="st", values="x")
        x = a.where(a > -60).combine_first(c.where(c > -60)).reindex(columns=STATES).sort_index()
        out.append(x.dropna(how="all"))
    return out


# ---------- power generation ----------
def grid_half_year(y, h):
    raw = get(GRID.format(y=y, h=h), missing_ok=True)
    if raw is None:
        return None
    head = list(pd.read_csv(io.BytesIO(raw), nrows=0).columns)
    fuels = {"gas": "from Natural Gas", "coal": "from Coal", "nuclear": "from Nuclear", "wind": "from Wind", "solar": "from Solar", "hydro": "from Hydro"}
    cols = {n: [c for c in head if p in c and c.endswith("(Adjusted)")] for n, p in fuels.items()}
    cols["demand"] = ["Demand (MW) (Adjusted)"]
    use = [c for v in cols.values() for c in v]
    d = pd.read_csv(io.BytesIO(raw), thousands=",", low_memory=False, usecols=["Region", "Data Date"] + use)
    o = pd.DataFrame({n: d[c].apply(pd.to_numeric, errors="coerce").sum(axis=1, min_count=1) for n, c in cols.items()})
    o["region"], o["date"] = d.Region, pd.to_datetime(d["Data Date"])
    return o.groupby(["region", "date"]).sum(min_count=1) / 1000          # GWh a day


def grid(start_year=2018, known=None):
    """Daily generation and demand by region, GWh. With `known`, only the last two half-years are downloaded again."""
    now = pd.Timestamp.now()
    halves = [(y, h) for y in range(start_year, now.year + 1) for h in ("Jan_Jun", "Jul_Dec")]
    halves = [x for x in halves if (2018, "Jul_Dec") <= x <= (now.year, "Jul_Dec" if now.month > 6 else "Jan_Jun")]
    if known is not None:
        halves = halves[-2:]
    parts = [grid_half_year(*x) for x in halves]           # one at a time: each file is about 50 MB
    new = pd.concat([p for p in parts if p is not None]).groupby(level=[0, 1]).sum(min_count=1)
    if known is not None:
        new = new.combine_first(known)
    return new.sort_index()


# ---------- official forecasts ----------
def steo(y, m):
    """The EIA Short-Term Energy Outlook of one month: rows of STEO_ROWS by month, as published at the time."""
    raw = get(f"https://www.eia.gov/outlooks/steo/archives/{MONTHS[m - 1]}{y % 100:02d}_base.xlsx", missing_ok=True)
    if raw is None or raw[:2] != b"PK":
        return None
    t = pd.read_excel(io.BytesIO(raw), sheet_name="5atab", header=None)
    cols = [pd.Timestamp(int(a), MONTHS.index(str(b)[:3].lower()) + 1, 1) for a, b in zip(t.iloc[2, 2:].ffill(), t.iloc[3, 2:])]
    v = t.iloc[4:, 2:].set_axis(cols, axis=1).set_index(t.iloc[4:, 0])
    v = v[~v.index.duplicated()].apply(pd.to_numeric, errors="coerce")
    return pd.DataFrame({k: v.loc[r] for k, r in STEO_ROWS.items() if r in v.index})


def degree_days(temps):
    return (BASE_F65 - temps).clip(lower=0), (temps - BASE_F65).clip(lower=0)
