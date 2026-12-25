"""Locations: network charging zones and the real battery sites inside them.

  python sites.py <zones.geojson> <uk-address.json.gz>

zones.geojson       NESO "GB Generation Charging Zones" (27 zones)
uk-address.json.gz  postcode directory from the npm package uk-address-lookup (ONSPD, Open Government Licence)
Writes results/zones.json (zone outlines, charges, loss factors) and results/sites.csv (battery units with coordinates).
Run once; both files are committed.
"""
import gzip
import json
import re
import sys
from pathlib import Path

import pandas as pd
import requests

from fetch import DATA, NESO, load

RES = Path(__file__).resolve().parent / "results"
RES.mkdir(exist_ok=True)

# GSP group that covers most of each zone. It sets the zone's transmission loss factor.
ZONE_GSP = {1: "_P", 2: "_P", 3: "_P", 4: "_P", 5: "_P", 6: "_P", 7: "_P", 8: "_P", 9: "_N", 10: "_N", 11: "_N", 12: "_N",
            13: "_F", 14: "_G", 15: "_M", 16: "_D", 17: "_A", 18: "_E", 19: "_D", 20: "_K", 21: "_K", 22: "_H", 23: "_C",
            24: "_J", 25: "_H", 26: "_H", 27: "_L"}
# Region used to pool balancing acceptances, since most single zones hold too few batteries
REGION = {**{z: "North Scotland" for z in range(1, 9)}, **{z: "Central and South Scotland" for z in (9, 10, 11, 12)},
          13: "North East and Yorkshire", 15: "North East and Yorkshire", 14: "North West and North Wales",
          16: "North West and North Wales", 19: "North West and North Wales", 17: "Midlands and East", 18: "Midlands and East",
          20: "South Wales and South West", 21: "South Wales and South West", 26: "South Wales and South West",
          27: "South Wales and South West", 22: "South East and London", 23: "South East and London",
          24: "South East and London", 25: "South East and London"}
# Units whose auction record has no postcode; approximate coordinates from the public site name
BY_NAME = {"V__MCEND001": (53.55, -0.49), "E_POTES-1": (55.0, -1.45), "E_WHTBB-1": (53.76, -2.45), "V__PHABI004": (57.14, -2.33),
           "V__NHABI005": (56.13, -3.20), "V__PHABI006": (56.25, -3.66), "T_WBURB-43": (53.36, -0.81), "V__AFEEL002": (51.9, 0.5)}


def inside(x, y, ring):
    ok, j = False, len(ring) - 1
    for i in range(len(ring)):
        (xi, yi), (xj, yj) = ring[i][:2], ring[j][:2]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            ok = not ok
        j = i
    return ok


def edge2(x, y, ring):
    return min((x - a[0]) ** 2 * .35 + (y - a[1]) ** 2 for a in ring)


def main(geo, post):
    gj = json.loads(Path(geo).read_text())
    rings = {}
    for f in gj["features"]:
        if f["geometry"]["coordinates"]:
            rings[int(f["properties"]["layer"][2:])] = [p[0] for p in f["geometry"]["coordinates"]]

    def zone_of(lat, lon):
        for z, rs in rings.items():
            if any(inside(lon, lat, r) for r in rs):
                return z
        return min(rings, key=lambda z: min(edge2(lon, lat, r) for r in rings[z]))      # coastal points: nearest outline

    pcs = json.load(gzip.open(post))["postcodes"]
    full = {p[0].replace(" ", ""): (p[1], p[2]) for p in pcs}
    out = pd.DataFrame([(p[0].split(" ")[0], p[1], p[2]) for p in pcs], columns=["o", "lat", "lon"]).groupby("o").mean()

    def locate(pc):
        if not isinstance(pc, str):
            return None
        k = pc.upper().replace(" ", "")
        if k in full:
            return full[k]
        o = pc.upper().split(" ")[0] if " " in pc else re.sub(r"\d[A-Z]{2}$", "", k) if len(k) > 4 else k
        return tuple(out.loc[o]) if o in out.index else None

    u = load("eac_units").sort_values("month").groupby("unit").agg(pc=("postcode", "last"), party=("party", "last"), qmax=("qmax", "max")).reset_index()
    b = load("bmu")
    s = u.merge(b, left_on="unit", right_on="nationalGridBmUnit", how="inner")
    rows = []
    for r in s.itertuples():
        ll = locate(r.pc) or BY_NAME.get(r.elexonBmUnit)
        z = zone_of(*ll) if ll else None
        rows.append({"bmu": r.elexonBmUnit, "ng": r.unit, "name": r.bmUnitName, "party": r.party, "mw_reg": r.generationCapacity,
                     "qmax": r.qmax, "lat": ll and round(ll[0], 3), "lon": ll and round(ll[1], 3), "zone": z,
                     "tlf": r.transmissionLossFactor, "gsp": r.gspGroupId})
    sites = pd.DataFrame(rows)
    sites.to_csv(RES / "sites.csv", index=False)

    rec = lambda i: pd.DataFrame(requests.get(f"{NESO}/api/3/action/datastore_search", params={"resource_id": i, "limit": 8000}).json()["result"]["records"])
    g = rec("ffc0adb8-5426-474e-94a3-a5f3f01a0cdb")
    g = g[(g.Publication == "Final") & (g.Year_FY >= 2025)]
    e = rec("af4501a0-6b96-4088-926c-7c7b0c499b08")
    e = e[(e.Publication == "Final") & (e.Year_FY >= 2025)]
    d2g = {1: "_P", 2: "_N", 3: "_F", 4: "_G", 5: "_M", 6: "_D", 7: "_B", 8: "_E", 9: "_A", 10: "_K", 11: "_J", 12: "_C", 13: "_H", 14: "_L"}
    print(e[e.Year_FY == 2027][["Zone_No", "Zone_Name", "EET Floored GBP per kW"]])
    tlf = b[b.gspGroupId.notna()].groupby("gspGroupId").transmissionLossFactor.median()
    print(tlf)
    zones = []
    for z, rs in sorted(rings.items()):
        t = {}
        for y, h in g[g.Zone_No == z].groupby("Year_FY"):
            h = h.sort_values("Published_Date").iloc[-1]
            t[str(y)] = [round(float(h[c]), 3) for c in ("SystemPeak GBP per kW", "SharedYearRound GBP per kW", "NotSharedYearRound GBP per kW", "Residual GBP per kW")]
            name = h.Zone_Name
        ex = {str(y): round(float(h.sort_values("Published_Date").iloc[-1]["EET Floored GBP per kW"]), 3)
              for y, h in e[e.Zone_No.map(d2g) == ZONE_GSP[z]].groupby("Year_FY")}
        zones.append({"zone": z, "name": name.replace("Scotlands", "Scotland"), "region": REGION[z], "tnuos": t, "eet": ex,
                      "tlf": round(float(tlf[ZONE_GSP[z]]), 4),
                      "rings": [[[round(x, 3), round(y, 3)] for x, y, *_ in r] for r in rs]})
    (RES / "zones.json").write_text(json.dumps(zones, separators=(",", ":")))
    print(sites.zone.map(REGION).value_counts(dropna=False), sites[sites.zone.isna()][["bmu", "name"]].to_string())


if __name__ == "__main__":
    main(*sys.argv[1:3])
