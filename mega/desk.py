"""Shared tools for the power desk search: guarded downloads and one scorer.

get(url, path)  download a file, refusing any date in the locked period
score(df)       pass-mark table from daily profit: columns gross, cost, mwh; index date
"""
import datetime as dt, os, re, threading, time
import numpy as np, pandas as pd, requests

LOCK = {"us": dt.date(2025, 1, 1), "gb": dt.date(2026, 1, 1)}
LOG = os.environ.get("DESK_LOG", "/home/user/desk/downloads.log")
_unlocked = os.environ.get("DESK_UNLOCK") == "lead"
_s = threading.local()


def _years(url):
    # any 20YY that starts a date or stands alone in the address
    return [int(y) for y in re.findall(r"(?<!\d)(20[0-3]\d)(?=\d{2}(?:\d{2})?(?!\d)|\d{4}T|-|_|\.|/|M|Q|$|&|:|[A-Za-z])", url)]


def get(url, path=None, region="us", tries=4, pause=0.0, allow_locked=False, **kw):
    """allow_locked=True only for documents such as manuals or fee tables, never prices or auction results."""
    lock = LOCK[region]
    if not (_unlocked or allow_locked) and any(y >= lock.year for y in _years(url)):
        raise PermissionError(f"locked period: {url}")
    if path and os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    if not hasattr(_s, "s"):
        _s.s = requests.Session()
    err = None
    for k in range(tries):
        try:
            r = _s.s.get(url, timeout=120, **kw)
            with open(LOG, "a") as f:
                f.write(f"{dt.datetime.utcnow():%F %T}\t{r.status_code}\t{len(r.content)}\t{url}\n")
            if r.status_code == 404:
                return None
            r.raise_for_status()
            if pause:
                time.sleep(pause)
            if path:
                os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
                tmp = f"{path}.{threading.get_ident()}.part"
                open(tmp, "wb").write(r.content)
                os.replace(tmp, path)
                return path
            return r.content
        except PermissionError:
            raise
        except Exception as e:
            err = e
            time.sleep(3 * (k + 1))
    raise RuntimeError(f"{url}: {err}")


def nw_t(x, lags=5):
    x = np.asarray(x, float)
    n = len(x)
    if n < 10 or x.std() == 0:
        return float("nan")
    e = x - x.mean()
    v = e @ e / n
    for l in range(1, lags + 1):
        v += 2 * (1 - l / (lags + 1)) * (e[l:] @ e[:-l]) / n
    return x.mean() / np.sqrt(v / n) if v > 0 else float("nan")


def score(df, lags=5, best=5, start=None, end=None, freq="D"):
    """df: index date, columns gross ($), cost ($), mwh. Every calendar day in range counts; no trade = 0."""
    df = df[["gross", "cost", "mwh"]].astype(float)
    df.index = pd.to_datetime(df.index)
    df = df.groupby(level=0).sum()
    idx = pd.date_range(start or df.index.min(), end or df.index.max(), freq=freq)
    df = df.reindex(idx, fill_value=0.0)
    net = df.gross - df.cost
    mwh = df.mwh.sum()
    h = len(net) // 2
    eq = net.cumsum()
    ann = 365 if freq == "D" else 12
    r = dict(
        periods=len(net), traded=int((df.mwh > 0).sum()), mwh=mwh, gross=df.gross.sum(), cost=df.cost.sum(), net=net.sum(),
        net_per_mwh=net.sum() / mwh if mwh else np.nan, t=nw_t(net, lags),
        sharpe=net.mean() / net.std() * np.sqrt(ann) if net.std() else np.nan,
        net_double_cost=(df.gross - 2 * df.cost).sum(), net_ex_best=net.sum() - net.nlargest(best).sum(),
        half1=net.iloc[:h].sum(), half2=net.iloc[h:].sum(), worst=net.min(),
        max_drawdown=(eq - eq.cummax().clip(lower=0)).min(), by_year=net.groupby(net.index.year).sum().round(0).to_dict())
    r["passes"] = bool(r["t"] >= 3.2 and min(r["net"], r["net_double_cost"], r["net_ex_best"], r["half1"], r["half2"]) > 0)
    return r
