"""inputs/stations.csv from the public list powerplantmatching (CC BY 4.0), with corrections.

  python stations.py path/to/powerplants.csv

The list gives one row per site with the year of the first unit. Sites with units of very different age are split, stations kept only as grid reserve
leave the market in April 2024 (end of the German law on substitute power stations), and double entries are removed.
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
ZONE = {"France": "FR", "Germany": "DE", "Belgium": "BE", "Netherlands": "NL"}
FUELS = ["Natural Gas", "Hard Coal", "Lignite", "Oil"]
RESERVE = 2024.25
# (zone, name in the list, fuel in the list) -> list of (name, fuel, technology, MW, year in, year out)
SPLIT = {
    ("DE", "Neurath", "Lignite"): [("Neurath BoA", "Lignite", 2120, 2012, 2033), ("Neurath D-E", "Lignite", 1211, 1975, RESERVE)],
    ("DE", "Niederaussem", "Lignite"): [("Niederaussem K", "Lignite", 944, 2002, 2030), ("Niederaussem G-H", "Lignite", 1276, 1974, 2030), ("Niederaussem E-F", "Lignite", 594, 1970, RESERVE)],
    ("DE", "Janschwalde", "Lignite"): [("Janschwalde A-D", "Lignite", 1860, 1985, 2028), ("Janschwalde E-F", "Lignite", 930, 1988, RESERVE)],
    ("DE", "Weissweiler", "Lignite"): [("Weisweiler G-H", "Lignite", 1319, 1975, 2029), ("Weisweiler F", "Lignite", 321, 1967, 2025)],
    ("DE", "Boxberg", "Lignite"): [("Boxberg N-P", "Lignite", 930, 1985, 2029), ("Boxberg Q", "Lignite", 857, 2000, 2038), ("Boxberg R", "Lignite", 640, 2012, 2038)],
    ("DE", "Lippendorf", "Lignite"): [("Lippendorf", "Lignite", 1750, 2000, 2035)],
    ("DE", "Grosskraftwerk Mannheim", "Hard Coal"): [("Mannheim 9", "Hard Coal", 843, 2015, 2031), ("Mannheim 6-8", "Hard Coal", 935, 1990, 2031)],
    ("DE", "Rheinhafen Dampfkraftwerk", "Hard Coal"): [("Karlsruhe 8", "Hard Coal", 842, 2014, 2031), ("Karlsruhe 7", "Hard Coal", 505, 1985, RESERVE)],
    ("DE", "Walsum", "Hard Coal"): [("Walsum 10", "Hard Coal", 725, 2013, 2031), ("Walsum 9", "Hard Coal", 370, 1988, RESERVE)],
    ("DE", "Datteln", "Hard Coal"): [("Datteln 4", "Hard Coal", 1052, 2020, 2038)],
    ("DE", "Heilbronn", "Hard Coal"): [("Heilbronn 7", "Hard Coal", 778, 1985, 2027), ("Heilbronn 5-6", "Hard Coal", 250, 1966, RESERVE)],
    ("FR", "Emile Huchet", "Lignite"): [("Emile Huchet 6", "Hard Coal", 595, 1981, 2027)],
    ("NL", "Maasvlakte Uniper", "Hard Coal"): [("Maasvlakte 3", "Hard Coal", 1070, 2016, 2030)],
    ("NL", "Eemshaven", "Hard Coal"): [("Eemshaven", "Hard Coal", 1560, 2015, 2030)],
    ("NL", "Amer", "Hard Coal"): [("Amer 9", "Hard Coal", 600, 1994, 2030)],
    ("NL", "Maasvlakte Onyx Timepoint", "Hard Coal"): [("Rotterdam Onyx", "Hard Coal", 731, 2015, 2030)],
    ("NL", "Eem", "Natural Gas"): [("Eemscentrale", "Natural Gas", 1750, 1996, None)],
    ("NL", "Claus", "Natural Gas"): [("Claus C", "Natural Gas", 1304, 2012, None)],
    ("NL", "Maxima", "Natural Gas"): [("Maxima", "Natural Gas", 880, 2010, None)],
    ("BE", "Seraing", "Natural Gas"): [("Seraing", "Natural Gas", 485, 1994, None)],
    ("BE", "Awirs", "Natural Gas"): [("Les Awirs", "Natural Gas", 875, 2025.8, None)],
    ("FR", "Martigues Ponteau", "Natural Gas"): [("Martigues", "Natural Gas", 930, 2012, None)],
}
ADD = [("DE", "Lunen Trianel", "Hard Coal", 735, 2013, 2032), ("DE", "Wilhelmshaven Onyx", "Hard Coal", 726, 2015, 2031)]
DROP = {("DE", "Mannheim", "Hard Coal"), ("DE", "Scholven Buer Scholven", "Hard Coal"), ("DE", "Voelklingen Fenne Model", "Hard Coal"), ("DE", "Wolfsburg North", "Hard Coal"),
        ("NL", "Eemshaven", "Natural Gas"), ("FR", "Emile Huchet", "Hard Coal")}
TO_RESERVE = ["Bexbach", "Weiher", "Heyden", "Scholven", "Bergkamen", "Altbach Deizisau", "Walheim", "Staudinger"]

if __name__ == "__main__":
    p = pd.read_csv(sys.argv[1])
    p = p[p.Country.isin(ZONE) & p.Fueltype.isin(FUELS) & (p.DateOut.isna() | (p.DateOut >= 2023)) & ~(p.DateIn > 2026.95)]
    rows = []
    for r in p.itertuples():
        k = (ZONE[r.Country], r.Name, r.Fueltype)
        if k in DROP:
            continue
        if k in SPLIT:
            for n, f, mw, a, b in SPLIT[k]:
                rows.append((k[0], n, f, "CCGT" if f == "Natural Gas" else "Steam Turbine", mw, a, b, r.lat, r.lon))
            continue
        out = RESERVE if r.Name in TO_RESERVE and k[2] == "Hard Coal" else r.DateOut
        rows.append((k[0], r.Name, r.Fueltype, r.Technology, r.Capacity, r.DateIn, out, r.lat, r.lon))
    for z, n, f, mw, a, b in ADD:
        rows.append((z, n, f, "Steam Turbine", mw, a, b, None, None))
    x = pd.DataFrame(rows, columns=["zone", "name", "fuel", "tech", "mw", "year_in", "year_out", "lat", "lon"])
    small = x[x.mw < 10]
    s = small.groupby(["zone", "fuel"]).mw.sum().reset_index().assign(name="Units below 10 MW", tech="Combustion Engine", year_in=2005)
    x = pd.concat([x[x.mw >= 10].sort_values(["zone", "fuel", "mw"], ascending=[True, True, False]), s]).round({"mw": 1, "lat": 3, "lon": 3})
    x.to_csv(ROOT / "inputs" / "stations.csv", index=False)
    on = x[~(x.year_out < 2026) & ~(x.year_in > 2026)]
    print(len(x), (on.pivot_table(index="fuel", columns="zone", values="mw", aggfunc="sum") / 1e3).round(1).to_string())
