"""Daily GB gas price (System Average Price, ONS, Open Government Licence) in £/MWh, saved to $PLANT_DATA/gas.parquet."""
import io
import re

import pandas as pd
import requests

from fetch import DATA

O = "https://www.ons.gov.uk"


def main():
    page = requests.get(O + "/economy/economicoutputandproductivity/output/datasets/systemaveragepricesapofgas", timeout=60).text
    link = re.search(r'href="(/file\?uri=[^"]+\.xlsx)"', page).group(1)
    raw = pd.read_excel(io.BytesIO(requests.get(O + link, timeout=120).content), sheet_name="1.Daily SAP Gas", header=None)
    h = raw.index[raw[0].astype(str).str.strip().eq("Date")][0]
    df = raw.iloc[h + 1:, :2].set_axis(["day", "gas"], axis=1)
    df["day"], df["gas"] = pd.to_datetime(df.day, errors="coerce"), pd.to_numeric(df.gas, errors="coerce") * 10
    df = df.dropna().sort_values("day")
    df.to_parquet(DATA / "gas.parquet", index=False)
    print(len(df), df.day.min(), df.day.max(), df.gas.describe().round(1).to_dict())


if __name__ == "__main__":
    main()
