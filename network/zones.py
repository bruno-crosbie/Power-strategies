"""Where each unit sits relative to the network boundaries, north to south. A unit in zone k is north of boundary k and south of boundary k-1.

Boundaries (NESO day-ahead names, with the planning name in brackets), read from the NESO network diagrams of October 2026:
  1 SSEN_S (B2)      north Highlands, Moray, Aberdeenshire and Shetland
  2 SSE_SP2 (B4)     adds Tealing: Seagreen, Perthshire, Angus
  3 SSE_GRMO, NKILGRMO (B5)  adds Argyll, Kintyre, Cruachan, Stirling, Fife
  4 SCOTEX (B6)      all of Scotland
  5 HARSPNBLY (B7)   adds Cumbria and Northumberland, with the Norway cable at Blyth
  6 SSHARN3 (B7a)    adds Teesside, Lancashire and the Heysham and Hartlepool nuclear stations
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

sys.path.append(str(HERE.parent / "weather-engine"))                    # after this folder, because both hold a study.py and a model.py
from farms import FARMS  # noqa: E402

ZONES = ["North Highlands and Aberdeenshire", "Perthshire, Angus and Seagreen", "Argyll, Stirling and Fife", "South Scotland",
         "Cumbria and Northumberland", "Teesside and Lancashire", "Rest of GB"]
BOUNDS = ["B2", "B4", "B5", "B6", "B7", "B7a"]

EXTRA = {   # wind farms missing from the weather engine's list
    "Kilbraur": (58.06, -4.05, "T_KILBW-1 E_KILBW-1"), "Millennium": (57.13, -4.85, "T_MILWW-1 E_MILWW-1"), "Beinn an Tuirc 3": (55.57, -5.57, "E_BETHW-1"),
    "Blary Hill": (55.53, -5.62, "E_BLARW-1"), "Brownieleys": (57.35, -2.10, "E_BRNLW-1"), "Clachan Flats": (56.26, -4.92, "E_CLFLW-1"), "Craig 2": (55.2, -3.1, "E_CRGTW-1"),
    "Cairn Duhie": (57.48, -3.72, "T_CAIRW-1"),
}
ALL = {**FARMS, **EXTRA}
# connection point differs from what the coordinates suggest
FORCE = {"Seagreen": 1, "Neart na Gaoithe": 3, "Inch Cape": 3, "Hywind": 0, "Kincardine": 0}


def _zone(name, a, b):
    if name in FORCE:
        return FORCE[name]
    if a > 56.85:
        return 0
    if a > 56.35 and b > -4.3:
        return 1
    if a > 56.02 or (a > 55.3 and b < -5.2):                 # Argyll and Kintyre connect through Inveraray and Crossaig
        return 2
    if a > 55.0 and b < -1.0 or (a > 54.75 and b < -3.9):
        return 3
    return None


SOUTH = {n: 5 for n in ("Barrow", "Ormonde", "Walney", "Walney Extension", "West of Duddon Sands", "Sofia")}   # Heysham and Lackenby substations; the rest of England and Wales is zone 6


def farm_zone():
    out = {}
    for n, (a, b, _) in ALL.items():
        z = _zone(n, a, b)
        out[n] = z if z is not None else SOUTH.get(n, 6)
    return out


OTHER = {   # Scottish and northern stations, storage and hydro
    0: "T_PEHE-1 T_FOYE-1 T_FOYE-2 T_BLHLB-1 T_BLHLB-2 T_BLHLB-3 T_BLHLB-4 E_FASN-3 E_FASN-4 E_DYCEB-1 E_MARK-1 E_KINCS-1 "
       "M_CAS-BEU01 M_CAS-CON01 M_CAS-GAR01 M_CAS-MOR01 T_GLNDO-1 T_FASN-1 T_FASN-2 2__PMARB001",
    1: "E_ARBRB-1 E_CUPAB-1 E_JAMBB-1 E_JAMBB-2 M_CAS-CLU01 T_ERRO-1 T_ERRO-2 T_ERRO-3",
    2: "T_CRUA-1 T_CRUA-2 T_CRUA-3 T_CRUA-4 E_CLAC-1 E_LITRB-1 E_ROARB-1 M_CAS-KIL01 T_FINL-1 T_NANT-1 M_SLOY-1 T_SLOY-2 T_SLOY-3 M_SLOY-4",
    3: "T_TORN-1 T_TORN-2 T_HUNB-7 T_HUNB-8 T_COALB-1 T_COALB-2 T_COALB-3 T_COALB-4 T_COALB-5 T_KILSB-1 T_KILSB-2 T_KILSB-3 T_KILSB-4 T_KILSB-5 T_KILSB-6 T_HRSTB-1 "
       "T_WHLWB-1 T_WISHB-1 E_BROXB-1 E_CATHB-1 E_ERSKB-1 E_SHILB-1 2__NCPPR001 2__NFLEX001 2__NFLEX002 2__NFLEX009 2__NFSEN007",
    5: "T_HRTL-1 T_HRTL-2 T_HEYM11 T_HEYM12 T_HEYM27 T_HEYM28 T_TSREP-1 T_WILCT-1 T_LIONB-1 T_LIONB-2 T_LIONB-3",
}


def unit_zone():
    """Every unit placed so far: unit -> zone number. Units not listed are in the rest of GB (6)."""
    z = {u: k for n, k in farm_zone().items() for u in ALL[n][2].split()}
    z.update({u: k for k, us in OTHER.items() for u in us.split()})
    return z


WIND = {u: n for n, (_, _, us) in ALL.items() for u in us.split()}
