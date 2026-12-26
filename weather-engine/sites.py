"""Places the weather is read at. Wind sites stand for groups of transmission-connected farms, temperature sites for demand centres,
solar sites for the areas with most panels. No capacity is typed in: the model learns each site's weight from outturn."""
WIND = {
    "Moray Firth": (58.2, -2.8), "Seagreen": (56.6, -1.8), "Neart na Gaoithe": (56.27, -2.3), "Dogger Bank": (54.8, 1.9),
    "Sofia": (55.0, 2.2), "Hornsea": (53.9, 1.75), "Humber": (53.65, 0.3), "Triton Knoll": (53.4, 0.85), "Dudgeon": (53.25, 1.35),
    "East Anglia": (52.2, 2.5), "Greater Gabbard": (51.9, 1.95), "Thames": (51.6, 1.45), "Rampion": (50.7, -0.25), "Walney": (54.05, -3.55),
    "Gwynt y Mor": (53.45, -3.5), "Robin Rigg": (54.75, -3.7), "Highland": (57.3, -4.6), "Caithness": (58.4, -3.5), "Shetland": (60.25, -1.3),
    "Whitelee": (55.7, -4.25), "Clyde": (55.45, -3.7), "Galloway": (55.2, -4.5), "Borders": (55.8, -2.6), "Argyll": (56.0, -5.4),
    "Aberdeenshire": (57.4, -2.5), "South Wales": (51.7, -3.65), "Mid Wales": (52.5, -3.6)}
TEMP = {"London": (51.5, -0.1), "Birmingham": (52.5, -1.9), "Manchester": (53.5, -2.3), "Leeds": (53.8, -1.5), "Glasgow": (55.85, -4.25),
        "Cardiff": (51.5, -3.2), "Newcastle": (55.0, -1.6), "Southampton": (50.9, -1.4)}
SOLAR = {"Cornwall": (50.4, -4.9), "Wiltshire": (51.2, -2.2), "Hampshire": (51.1, -1.2), "Kent": (51.2, 0.7), "East Anglia": (52.4, 0.8),
         "Lincolnshire": (53.0, -0.3), "Midlands": (52.3, -1.6), "Pembrokeshire": (51.75, -4.5)}
