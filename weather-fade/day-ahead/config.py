"""Every setting for the day-ahead weather fade, in one place. Change things here, not in the code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"                     # downloaded data (git-ignored)
RESULTS = ROOT / "results"               # backtest output (committed, read by the dashboard)
DOCS = ROOT.parent.parent / "docs"       # GitHub Pages folder
for p in (DATA, RESULTS):
    p.mkdir(parents=True, exist_ok=True)

TZ = "Europe/London"

# ---------------------------------------------------------------- data
START = "2024-03-15"                     # Open-Meteo keeps forecasts by lead time from about here
PRICE_START = "2021-09-20"               # prices, wind outturn and Elexon forecasts (round 3) from here
MODELS = ["ecmwf_ifs025", "gfs_global", "icon_global"]   # UK Met Office has no 100 m wind in the archive

# Rough centres of the big GB wind clusters (same points as the week-ahead research)
WIND_SITES = {
    "dogger_hornsea": (54.2, 1.9),
    "east_anglia_thames": (52.0, 2.0),
    "lincs_triton": (53.4, 0.9),
    "moray_firth": (58.2, -2.8),
    "forth_tay": (56.5, -1.9),
    "irish_sea": (54.0, -3.6),
    "s_scotland_onshore": (55.5, -3.8),
    "highlands_onshore": (57.4, -4.6),
}
TEMP_SITES = {"london": (51.5, -0.12), "birmingham": (52.48, -1.9), "manchester": (53.48, -2.24), "glasgow": (55.86, -4.25)}
SOLAR_SITES = {"south_east": (51.3, 0.5), "south_west": (50.9, -3.0)}

# ---------------------------------------------------------------- timing
# We decide at 09:00 UK on D-1, before the N2EX auction closes (09:50).
# Open-Meteo "previous_dayK" for valid hour T comes from the 6-hourly run started at floor6(T) - 24K h.
# A run is assumed public 8 h after it starts. So for delivery hours from 06 UTC on D, lead 1 comes from
# D-1 06/12/18Z runs that are published AFTER the auction: not usable. Lead 2 (run at floor6(T) - 48 h)
# is public by 02:00 UTC on D-1 at the latest, so it is the newest forecast we can safely use for every hour.
LEAD_NOW = 2                             # newest run public before the auction, for every delivery hour
LEAD_PREV = 3                            # the run a day earlier, for forecast momentum

# ---------------------------------------------------------------- baseline rule
EXTREME_PCT = 0.10                       # fade when wind forecast is in the bottom or top 10%
CLIMATE_WINDOW_DAYS = 90                 # percentile is versus the previous 90 days of forecasts (past only)
DISAGREE_ABOVE_MEDIAN = True             # and weather models disagree more than usual

# ---------------------------------------------------------------- trading
POSITION_MW = 10                         # per traded hour
COST_GBP_MWH = 3.0                       # hurdle: fees, bid-offer, slippage (round trip)
COST_STRESS_GBP_MWH = 5.0                # wider-cost sensitivity
DAILY_LOSS_LIMIT_GBP = 20_000            # stop trading the rest of the day's hours beyond this (reported)

# ---------------------------------------------------------------- testing protocol
TRAIN_END = "2025-12-31"                 # train / tune up to here
VALID_END = "2026-06-30"                 # validation up to here
# Jul 2026 onward is the hold-out: reported once, never used to choose settings.
