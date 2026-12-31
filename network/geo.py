"""Map for the page: GB outline (union of NESO charging zones) and the NESO boundary lines, in one small JSON of longitude and latitude."""
import json
import sys

import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform, unary_union

KEEP = {"B2": "B2", "B4": "B4", "B5": "B5", "B6": "B6", "B7": "B7", "B7a": "B7a", "B9": "B9"}


def main(lines, zones, out):
    r = shapefile.Reader(lines)
    names = [f[0] for f in r.fields[1:]]
    tf = Transformer.from_crs(CRS.from_wkt(open(lines[:-4] + ".prj").read()), 4326, always_xy=True).transform
    res = {}
    for s in r.shapeRecords():
        rec = dict(zip(names, s.record))
        n = next((str(v) for v in rec.values() if str(v) in KEEP), None)
        if n:
            g = transform(tf, shape(s.shape.__geo_interface__)).simplify(0.01)
            parts = [g] if g.geom_type == "LineString" else list(g.geoms)
            res[n] = [[[round(a, 3), round(b, 3)] for a, b in p.coords] for p in parts]
    z = json.load(open(zones))
    g = unary_union([shape(f["geometry"]).buffer(0.004) for f in z["features"]]).simplify(0.012)
    polys = [p for p in (g.geoms if g.geom_type == "MultiPolygon" else [g]) if p.area > 0.004]
    land = [[[round(a, 3), round(b, 3)] for a, b in p.exterior.coords] for p in polys]
    json.dump({"land": land, "lines": res}, open(out, "w"), separators=(",", ":"))
    print({k: sum(map(len, v)) for k, v in res.items()}, len(land), sum(map(len, land)))


if __name__ == "__main__":
    main(*sys.argv[1:])
