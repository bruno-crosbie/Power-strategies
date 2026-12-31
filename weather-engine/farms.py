"""GB wind farms with their own metering: name -> (latitude, longitude, balancing units). Positions are farm centres, to about 5 km."""
from __future__ import annotations

FARMS = {
    # offshore
    "Aberdeen Bay": (57.22, -1.98, "T_ABRBO-1"), "Beatrice": (58.24, -2.87, "T_BEATO-1 T_BEATO-2 T_BEATO-3 T_BEATO-4"),
    "Moray East": (58.19, -2.70, "T_MOWEO-1 T_MOWEO-2 T_MOWEO-3"), "Moray West": (58.10, -3.00, "T_MOWWO-1 T_MOWWO-2 T_MOWWO-3 T_MOWWO-4"),
    "Hywind": (57.48, -1.36, "E_HYWDW-1"), "Kincardine": (57.00, -1.85, "E_KINCW-1"),
    "Seagreen": (56.60, -1.75, "T_SGRWO-1 T_SGRWO-2 T_SGRWO-3 T_SGRWO-4 T_SGRWO-5 T_SGRWO-6"), "Neart na Gaoithe": (56.27, -2.25, "T_NNGAO-1 T_NNGAO-2"),
    "Inch Cape": (56.50, -2.18, "T_INCWO-1 T_INCWO-2 T_INCWO-3 T_INCWO-4"),
    "Dogger Bank A": (54.75, 1.95, "T_DBAWO-1 T_DBAWO-2 T_DBAWO-3 T_DBAWO-4 T_DBAWO-5"), "Dogger Bank B": (55.00, 1.65, "T_DBBWO-1 T_DBBWO-2 T_DBBWO-3 T_DBBWO-4 T_DBBWO-5"),
    "Sofia": (55.00, 2.25, "T_SOFOW-11 T_SOFOW-12 T_SOFOW-21 T_SOFOW-22"), "Hornsea 1": (53.88, 1.79, "T_HOWAO-1 T_HOWAO-2 T_HOWAO-3"),
    "Hornsea 2": (53.94, 1.69, "T_HOWBO-1 T_HOWBO-2 T_HOWBO-3"), "Westermost Rough": (53.81, 0.15, "T_WTMSO-1"), "Humber Gateway": (53.64, 0.29, "T_HMGTO-1 T_HMGTO-2"),
    "Triton Knoll": (53.50, 0.80, "T_TKNEW-1 T_TKNWW-1"), "Race Bank": (53.28, 0.84, "T_RCBKO-1 T_RCBKO-2"), "Lincs": (53.19, 0.49, "T_LNCSW-1 T_LNCSW-2"),
    "Sheringham Shoal": (53.13, 1.15, "T_SHRSW-1 T_SHRSW-2"), "Dudgeon": (53.26, 1.38, "T_DDGNO-1 T_DDGNO-2 T_DDGNO-3 T_DDGNO-4"),
    "East Anglia One": (52.23, 2.49, "T_EAAO-1 T_EAAO-2"), "Greater Gabbard": (51.88, 1.94, "T_GRGBW-1 T_GRGBW-2 T_GRGBW-3"),
    "Galloper": (51.88, 2.04, "T_GANW-11 T_GANW-13 T_GANW-22 T_GANW-24"), "Gunfleet Sands": (51.73, 1.23, "T_GNFSW-1 T_GNFSW-2"),
    "London Array": (51.63, 1.50, "T_LARYW-1 T_LARYW-2 T_LARYW-3 T_LARYW-4"), "Thanet": (51.43, 1.63, "T_THNTO-1 T_THNTO-2"), "Rampion": (50.67, -0.27, "T_RMPNO-1 T_RMPNO-2"),
    "Barrow": (53.98, -3.28, "T_BOWLW-1"), "Ormonde": (54.09, -3.44, "T_OMNDW-1"), "Walney": (54.05, -3.52, "T_WLNYW-1 T_WLNYO-2"),
    "Walney Extension": (54.09, -3.74, "T_WLNYO-3 T_WLNYO-4"), "West of Duddon Sands": (53.98, -3.46, "T_WDNSO-1 T_WDNSO-2"),
    "Burbo Bank": (53.48, -3.19, "E_BURBO"), "Burbo Extension": (53.48, -3.27, "T_BRBEO-1"), "Gwynt y Mor": (53.46, -3.58, "T_GYMR-15 T_GYMR-17 T_GYMR-26 T_GYMR-28"),
    # Shetland and north Highlands
    "Viking": (60.25, -1.27, "T_VKNGW-1 T_VKNGW-2 T_VKNGW-3 T_VKNGW-4"), "Baillie": (58.57, -3.67, "E_BABAW-1"), "Limekiln": (58.52, -3.76, "T_LIMKW-1"),
    "Strathy North": (58.50, -4.02, "T_STRNW-1"), "Bad a Cheo and Halsary": (58.43, -3.42, "T_BDCHW-1 T_HALSW-1"), "Camster": (58.40, -3.25, "E_CMSTW-2 E_BNWKW-1 2__PSMAE003"),
    "Gordonbush": (58.07, -3.95, "T_GORDW-1 T_GORDW-2"), "Creag Riabhach": (58.10, -4.60, "T_CREAW-1"), "Coire na Cloiche": (57.78, -4.35, "E_CNCLW-1 E_STRHW-1"),
    "Lochluichart": (57.69, -4.78, "T_LCLTW-1 T_CRMLW-1"), "Edinbane": (57.45, -6.42, "T_EDINW-1"), "Beinneun": (57.10, -4.92, "T_BEINW-1"), "Bhlaraidh": (57.24, -4.58, "T_BHLAW-1"),
    "Corriegarth": (57.17, -4.38, "T_CGTHW-1"), "Stronelairg": (57.09, -4.47, "T_STLGW-1 T_STLGW-2 T_STLGW-3"), "Dunmaglass": (57.25, -4.25, "T_DUNGW-1"),
    "Farr and Glen Kyllachy": (57.31, -4.09, "T_FARR-1 T_FARR-2 T_GLNKW-1"), "Moy": (57.39, -4.03, "E_MOYEW-1"), "Berry Burn": (57.46, -3.49, "E_BRYBW-1 E_HLGLW-1"),
    "Pauls Hill": (57.44, -3.42, "2__PENEC002"), "Rothes": (57.51, -3.33, "2__PENEC001"), "Dorenell": (57.38, -3.07, "T_DOREW-1 T_DOREW-2"), "Hill of Towie": (57.52, -3.02, "E_HLTWW-1"),
    "Glens of Foudland": (57.39, -2.65, "E_GLOFW-1 E_GDSTW-1"), "Tullo": (56.86, -2.42, "E_TULWW-1 E_TULWW-2"), "Tullymurdoch": (56.68, -3.30, "E_TLYMW-1"),
    # Argyll and central belt
    "Carraig Gheal": (56.32, -5.27, "T_CRGHW-1"), "An Suidhe": (56.23, -5.22, "T_ANSUW-1"), "A'Chruach": (56.08, -5.32, "T_ACHRW-1"), "Freasdail": (55.77, -5.50, "T_FSDLW-1 T_COUWW-1"),
    "Beinn an Tuirc": (55.55, -5.58, "E_BTUIW-2 E_BTUIW-3"), "Griffin": (56.58, -3.77, "T_GRIFW-1 T_GRIFW-2"), "Calliachar": (56.55, -3.93, "E_CLDRW-1"), "Braes of Doune": (56.27, -4.05, "E_BRDUW-1"),
    "Whitelee": (55.68, -4.27, "T_WHILW-1 T_WHILW-2"), "Black Law": (55.77, -3.74, "T_BLLA-1 T_BLLA-2"), "Pates Hill and Harburnhead": (55.81, -3.56, "E_HBHDW-1 T_TRLGW-1"),
    "Greengairs": (55.91, -3.92, "E_GRGRW-1"), "Dersalloch": (55.34, -4.47, "T_DRSLW-1"),
    # Lanarkshire, Ayrshire and Dumfriesshire
    "Kype Muir": (55.62, -4.03, "T_KPMRW-1 T_KYPEW-1 E_ABRTW-1"), "Douglas": (55.58, -3.90, "T_DWEXW-1 T_DOUGW-1 T_GLWSW-1 T_CUMHW-1 T_CUMHW-2 T_PRSTW-1 T_DALQW-1 T_BROCW-1 T_HAHAW-1 T_HAGHW-2"),
    "Middle Muir and Andershaw": (55.53, -3.78, "T_MIDMW-1 E_ASHWW-1 T_KENNW-1"), "Clyde": (55.46, -3.65, "T_CLDCW-1 T_CLDNW-1 T_CLDSW-1"), "Harestanes": (55.25, -3.55, "T_HRSTW-1 E_DALSW-1 T_MYGPW-1"),
    "Ewe Hill": (55.14, -3.32, "T_EWHLW-1 E_SWBKW-1 T_CRDEW-1 T_CRDEW-2 E_MINSW-1"), "Hare Hill and Sandy Knowe": (55.36, -4.02, "E_HRHLW-1 T_SAKNW-1 T_SANQW-1 T_SANQW-2 T_SANQW-3 T_WHIHW-1 T_TWSHW-1"),
    "Pencloe and Afton": (55.32, -4.17, "T_AFTOW-1 T_PLOEW-1 T_ENHLW-1"), "Windy Standard and Windy Rig": (55.29, -4.18, "T_WISTW-2 T_WDRGW-1 T_BENBW-1"), "South Kyle": (55.30, -4.31, "T_SOKYW-1"),
    "North Kyle": (55.41, -4.40, "T_NOKYW-1 T_NOKYW-2"), "Hadyard Hill": (55.26, -4.72, "T_HADHW-1 E_ASLVW-1 E_KHLLW-1"), "Mark Hill": (55.13, -4.81, "T_MKHLW-1"), "Arecleoch": (55.07, -4.83, "T_ARCHW-1"),
    "Kilgallioch": (55.06, -4.72, "T_KLGLW-1 T_KLGLW-2"), "Airies and Glenchamber": (54.93, -4.75, "E_AIRSW-1 E_GLCHW-1 T_GNAPW-1"), "Blackcraig": (55.11, -4.12, "T_BLKWW-1"),
    # Lothian and Borders
    "Crystal Rig": (55.89, -2.52, "T_CRYRW-2 T_CRYRW-3 T_CRYRW-4"), "Aikengall": (55.90, -2.44, "T_AKGLW-2 T_AKGLW-3"), "Fallago Rig": (55.82, -2.70, "T_FALGW-1"),
    "Dun Law, Pogbie and Toddleburn": (55.79, -2.83, "T_DNLWW-1 T_PGBIW-1 T_KTHLW-1 T_TDBNW-1"), "Pines Burn": (55.33, -2.72, "E_PIBUW-1"),
    # Wales
    "Pen y Cymoedd": (51.70, -3.62, "T_PNYCW-1"), "Rhigos": (51.74, -3.58, "T_RREW-1 T_RRWW-1"),
}
# Points for sunshine and temperature, spread over the solar fleet of England, Wales and southern Scotland
SUN = {f"{a:.2f}/{b:.2f}": (a, b) for a, b in ((50.25, -5.0), (50.5, -4.25), (50.75, -3.5), (51.0, -4.0), (51.0, -2.75), (50.75, -2.25), (51.25, -1.5), (50.9, -0.75), (51.1, 0.5), (51.25, 1.0),
       (51.75, -4.5), (51.6, -3.25), (51.75, -2.25), (51.75, -1.25), (51.75, 0.5), (52.25, 0.25), (52.25, 1.25), (52.75, 0.75), (52.25, -1.0), (52.5, -2.25), (52.75, -1.25), (52.75, -0.25),
       (53.25, -0.5), (53.25, -1.25), (53.25, -2.75), (53.25, -4.0), (53.75, -1.5), (54.0, -0.75), (54.5, -1.5), (55.0, -1.75), (55.75, -4.0), (56.25, -3.25))}
UNITS = {u: f for f, (_, _, us) in FARMS.items() for u in us.split()}

_lat, _lon = [v[0] for v in FARMS.values()], [v[1] for v in FARMS.values()]
_SEA = 36                                                                       # the first 36 farms are offshore


def _region(i, a, b):
    if a > 59:
        return 0
    if i >= _SEA:
        return 1 if a > 56.45 else 2 if a > 54.8 else 3
    return 4 if a > 57 else 5 if a > 56 else 6 if b < -2.5 else 7 if a > 54.5 else 8 if a > 52.8 else 9


REGION = [_region(i, a, b) for i, (a, b) in enumerate(zip(_lat, _lon))]         # Shetland, onshore north to south, offshore by sea area
