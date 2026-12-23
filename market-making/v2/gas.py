"""Daily GB gas price for the terminal: System Average Price (SAP), published weekly by the ONS.   python v2/gas.py"""
from __future__ import annotations

import io
import json
import re

import numpy as np
import pandas as pd
import requests

from export_terminal import FIRST, WEB, pack

PAGE = "https://www.ons.gov.uk/economy/economicoutputandproductivity/output/datasets/systemaveragepricesapofgas"


def fetch() -> pd.Series:
    """£/MWh of gas per day."""
    g = lambda u: requests.get(u, timeout=60, headers={"User-Agent": "Mozilla/5.0"}); r = g(PAGE); r.raise_for_status()
    f = g("https://www.ons.gov.uk" + re.search(r'href="(/file\?uri=[^"]+\.xlsx)"', r.text)[1]); f.raise_for_status()
    s = pd.read_excel(io.BytesIO(f.content), sheet_name="1.Daily SAP Gas", header=4).iloc[:, :2]; s.columns = ["day", "p"]
    s["day"], s["p"] = pd.to_datetime(s.day, errors="coerce"), pd.to_numeric(s.p, errors="coerce"); return s.dropna().drop_duplicates("day").set_index("day").p * 10      # p/kWh -> £/MWh


def main():
    s = fetch(); s = s.reindex(pd.date_range(FIRST, s.index.max())); assert len(s) > 1700 and np.nanmax(s) < 1000
    (WEB / "gas.json").write_text(json.dumps({"last": str(s.last_valid_index().date()), "sap": pack(s, .01)}, separators=(",", ":"))); print("gas to", s.index.max().date())


if __name__ == "__main__": main()
