"""Build docs/failed-research/data/research.json from the stored results.

python failed-research/build.py

Text is written here. Every plotted number is read from a results file, except those marked NOTE, which come from a
write-up in the repository. Signs are set so that a positive t-statistic supports the idea.
"""
import csv, json, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GH = "https://github.com/bruno-crosbie/Power-strategies/"
TREE, PR32 = GH + "tree/main/", GH + "pull/32"
load = lambda p: json.loads((ROOT / p).read_text())

REASONS = [
    ("noise", "Did not repeat", "Profitable when versions were selected, gone on unseen data."),
    ("both", "Lost from the start", "The best version already lost money, or made none, in the selection period."),
    ("days", "A few days carried it", "The profit disappears without the best five days."),
    ("cost", "Smaller than the cost", "The effect was present but did not cover the cost of trading."),
    ("price", "Price did not follow", "The physical effect was measured, but gave no price move to trade."),
    ("signal", "Forecast did not improve", "The new data did not improve the forecast, so no trade was built."),
    ("open", "Not settled", "Promising on one test and not on another. Not used until new prices decide."),
]
ideas = []


def add(id, market, name, claim, chain, links, reason, status, result, learnt, periods, passmark, link, sel=None, uns=None, profit=None, versions=None, chosen=None, path=None, years=None, unit="t"):
    ideas.append(dict(id=id, market=market, name=name, claim=claim, chain=chain, links=links, reason=reason, status=status, result=result,
                      learnt=learnt, periods=periods, passmark=passmark, link=link, sel=sel, uns=uns, profit=profit or [], versions=versions,
                      chosen=chosen, path=path, years=years))


r2 = lambda x: None if x is None else round(x, 2)
money = lambda v, c="£": ("−" if v < 0 else "+") + c + (f"{abs(v)/1000:.1f}k" if abs(v) >= 1000 else f"{abs(v):.0f}")
per = lambda v, c, u: ("−" if v < 0 else "+") + c + f"{abs(v):.2f}/{u}"

# ------------------------------------------------------------------ GB power, five ideas
D, U, C = [load(f"failed-research/gb-power-ideas/{f}.json") for f in ("design_results", "unseen_results", "chosen")]
rows = list(csv.DictReader(open(HERE / "gb-power-ideas/unseen_daily_profit.csv")))
GB_P = ["Sep 2021 to Dec 2024", "Jan 2025 to 23 Dec 2026"]


def gb(key, id, name, claim, chain, links, reason, result, learnt):
    i = next(n for n, v in enumerate(D[key]) if v["params"] == C[key]); s, u = D[key][i], U[key]
    cum, path = 0, []
    for n, r in enumerate(rows):
        cum += float(r[key])
        if n % 7 == 6 or n == len(rows) - 1: path.append([r["day"], round(cum)])
    add(id, "GB", name, claim, chain, links, reason, "failed", result, learnt, GB_P, "t of 2.8" if "reversed" not in key else "t of 2.9",
        TREE + "failed-research/gb-power-ideas", r2(s["t"]), r2(u["t"]), [money(s["profit"]), money(u["profit"])],
        [r2(v["t"]) for v in D[key]], i, dict(unit="£", label="Profit on unseen data, 10 MW, after costs", points=path),
        dict(unit="£", split="2025", values={**s["by_year"], **u["by_year"]}))


gb("Subsidy cliff", "subsidy-cliff", "Subsidy cliff",
   "Wind farms on newer contracts lose their subsidy when the day-ahead price is negative, so some switch off. The traded price should then end above the auction price.",
   [["wind", "Day-ahead price goes negative"], ["plant", "Subsidised wind switches off"], ["trade", "Buy in the auction, sell within-day"]], ["na", "fail"], "cost",
   "The price did rise by £2.16/MWh on average, against an assumed cost of £3/MWh. The rule traded on 18 days in two years.",
   "Negative-price hours are too few, and the rebound too small, to pay for two trades.")
gb("One-way valve", "one-way-valve", "One-way valve",
   "When the interconnectors are already importing all they can, a shortage must be met at home, so the imbalance price can only jump up.",
   [["cable", "Interconnectors at their limit"], ["spike", "Shortage has no outlet"], ["trade", "Buy within-day, settle at imbalance"]], ["na", "fail"], "both",
   "All four versions lost money in the selection period, and the best one lost again on unseen data.",
   "Interconnector flows are public, so the within-day price probably contains the risk already.")
gb("Cold fleet", "cold-fleet", "Cold fleet",
   "Gas plants that have been off need long, costly starts that sometimes fail. The day-ahead price should understate the risk when tomorrow needs far more plant than has run lately.",
   [["plant", "Many plants must start cold"], ["spike", "Failed starts raise the evening price"], ["trade", "Buy the evening day-ahead, sell within-day"]], ["na", "fail"], "both",
   "The trade lost £137k in the selection period. The market did the opposite of the idea and overpaid for these evenings.",
   "The auction already charges for start-up risk, and charged too much for it in 2021 and 2022.")
gb("Cold fleet (reversed)", "cold-fleet-reversed", "Cold fleet, reversed",
   "Follow-up to the result above. If evenings that need cold plants are overpriced day-ahead, selling them should pay.",
   [["plant", "Many plants must start cold"], ["spike", "Auction overpays for the risk"], ["trade", "Sell the evening day-ahead, buy back within-day"]], ["ok", "fail"], "noise",
   "The gap averaged £18.62/MWh in 2021 to 2024 and £4.40/MWh in 2025 and 2026. Of the £218k selection profit, £212k came from 2021 and 2022.",
   "The premium was real in the energy crisis and has mostly closed since.")
gb("Grid clock", "grid-clock", "Grid clock",
   "Mains frequency drives synchronous clocks, and the operator corrects accumulated clock error. A slow clock means the system must run fast, which means buying energy.",
   [["clock", "Clock runs behind"], ["wave", "Operator lifts the frequency"], ["trade", "Buy within-day, settle at imbalance"]], ["na", "fail"], "noise",
   "Selection profit was £151k, of which £152k came from 2021 and 2022. The unseen period lost £60k over 597 trading days.",
   "A profit that stops in the third year of a four-year sample is a warning in itself.")
gb("Once bitten", "once-bitten", "Once bitten",
   "Traders hurt by an imbalance spike yesterday buy too much cover in the same half-hour today, which pushes the system the other way.",
   [["spike", "Price spike yesterday"], ["shield", "Traders buy extra cover today"], ["trade", "Bet against a repeat"]], ["na", "fail"], "both",
   "Every version lost in the selection period, because spikes tend to repeat. On unseen data the result was £159 over two years.",
   "Spikes in the same half-hour were more likely to repeat than to reverse.")

# ------------------------------------------------------------------ GB gas, solar, nuclear, week-ahead weather
SC, FF, FV = load("solar-check/results/scores.json"), load("french-nuclear/results/fit.json"), load("french-nuclear/results/validate.json")
add("satellite-sunlight", "GB", "Satellite sunlight",
    "Satellite images by 11:00 show how sunny the morning was. That should correct the afternoon solar forecast before the market does.",
    [["satellite", "Sunlight measured by 11:00"], ["sun", "Better afternoon solar forecast"], ["trade", "Trade the afternoon price"]], ["fail", "na"], "signal", "failed",
    "The satellite input made the 2025 forecast slightly worse: 696 MW average error against 691 MW. The 2026 data was left unused.",
    "The operator's own late-morning forecast was already as good.",
    ["2024", "2025"], "Lower forecast error than the operator", TREE + "solar-check", SC["2024"]["satellite_gain"]["t"], SC["2025"]["satellite_gain"]["t"],
    ["2.3 MW better", "5.6 MW worse"], versions=[r["t"] for r in load("solar-check/results/variants_2025.json") if r["input"].startswith("satellite")])
add("french-nuclear-heat", "GB", "French nuclear and river heat",
    "Reactors on the Rhône and Garonne must cut output when the river is too warm. Hot weather should predict the cuts, and British prices should be slow to react.",
    [["thermo", "Hot weather, low river"], ["plant", "Reactors cut output"], ["trade", "Buy British power early"]], ["fail", "na"], "signal", "failed",
    "Adding heat and river flow raised the one-day forecast error from 681 MW to 720 MW on 2023 and 2024. Assuming no change was best, at 596 MW.",
    "Regional output mixes heat cuts with larger refuelling and repair outages. Outage notices with a stated cause would separate them.",
    ["Summers 2016 to 2022", "Summers 2023 and 2024"], "Lower forecast error than recent output alone", TREE + "french-nuclear",
    FF["forecast_mw"][0]["t"], FV["forecast_mw"][0]["t"], ["10 MW better", "39 MW worse"])
# NOTE: next three read from the text outputs in failed-research/gb-gas-and-solar
add("wind-to-gas", "GB", "Wind surprise to gas price",
    "When wind falls short of the forecast, gas plants burn more. The gas price should rise the next day.",
    [["wind", "Less wind than forecast"], ["flame", "Gas plants burn more"], ["trade", "Buy gas for the next day"]], ["ok", "fail"], "price", "failed",
    "Each 1 GW of missing wind raised gas plant output by about 0.6 GW. The next day's gas price moved 0.07% per GW in 2025 and 2026.",
    "Wind is large for the power market and small for the gas market, where storage and imports absorb it.",
    ["2022 to 2024", "2025 and 2026"], "Measurable next-day move", TREE + "failed-research/gb-gas-and-solar", 2.06, 0.85, ["+0.86% per GW", "+0.07% per GW"])
add("solar-capacity", "GB", "Missing solar panels",
    "New solar panels appear in the official forecast late, so solar output is underestimated and the day-ahead price should be too high.",
    [["sun", "Panels missing from the forecast"], ["curve", "Output beats the forecast"], ["trade", "Sell day-ahead, buy within-day"]], ["ok", "fail"], "price", "failed",
    "Output beat the forecast by 7.9%, close to the 7.0% capacity gap. The recent miss did not predict the price gap, and the sign was the wrong way round.",
    "A solar surprise moves the price by £4.4/MWh per GW, but the steady part of the miss does not. This suggests the market already allows for it.",
    ["None", "2024 and 2025"], "Measurable price gap", TREE + "failed-research/gb-gas-and-solar", None, -1.63, ["", "Wrong direction"])
for f, id, name, claim, chain, case, reason, result, learnt in [
    ("power_week_ahead", "week-ahead-power", "Week-ahead wind fade",
     "Traders trust five to seven day wind forecasts too much, so an extreme forecast for next week should be faded.",
     [["wind", "Extreme forecast for next week"], ["curve", "Forecast drifts back to normal"], ["trade", "Trade against the forecast"]], "75%", "cost",
     "Forecasts were reliable to about five days. Only days six and seven drift back, and the average over a week is too small to cover £1/MWh.",
     "Modern wind forecasts leave little to fade a week ahead."),
    ("nbp_week_ahead", "week-ahead-gas", "Week-ahead gas fade",
     "The same idea for gas: fade forecasts of cold or calm weeks, which raise gas demand.",
     [["thermo", "Cold week forecast"], ["curve", "Forecast drifts back to normal"], ["trade", "Trade gas against the forecast"]], "25%", "noise",
     "The rule made 12 trades on unseen weeks and lost. Weather explained little of the weekly gas price change.",
     "Weekly gas prices follow LNG, Norwegian supply and storage more than British weather.")]:
    s = load(f"weather-fade/results/{f}.json")["stats"]["week_ahead"][case]
    add(id, "GB", name, claim, chain, ["na" if f[0] == "n" else "ok", "fail"], reason, "failed", result + f" Real week-ahead quotes are not free, so the market price was simulated, here with {case} trust in the forecast.",
        learnt, ["Sep 2024 to Aug 2025", "Sep 2025 to Oct 2026"], "Profit on the unseen year", TREE + "weather-fade", s["selection"]["t_stat"], s["holdout"]["t_stat"],
        [money(s["selection"]["pnl"]), money(s["holdout"]["pnl"])])

# ------------------------------------------------------------------ United States
Q = load("failed-research/inputs/us-power.json")
P3 = "t of 2, profit without the best five days"
US1 = ["Jul 2022 to Dec 2023", "Jan 2024 to 23 Jun 2025"]
mwh = lambda v: per(v, "$", "MWh")
for r, id, name, claim, chain, reason, result, learnt in [
    ("r1", "always-sell", "Always sell day-ahead", "Buyers pay extra to fix a price the day before. Selling every hour day-ahead and buying back in real time should collect that premium.",
     [["shield", "Buyers want certainty"], ["curve", "Day-ahead price sits too high"], ["trade", "Sell every hour, buy back"]], "cost",
     "The premium was $0.88/MWh before a $1/MWh cost, so nothing was left across five market hubs.", "The premium exists, but only selected hours are worth selling. This led to the California strategy."),
    ("r2", "follow-premium", "Follow the recent premium", "A market that has been overpriced for the last 60 days should stay overpriced.",
     [["calendar", "60 days of overpricing"], ["curve", "Premium continues"], ["trade", "Trade the same side"]], "both",
     "The rule lost in both periods, by $1.69/MWh and then $0.66/MWh.", "A 60-day average of the gap did not carry forward."),
    ("r3", "price-regression", "Price history model", "A regression on recent day-ahead and real-time prices should predict the next gap between them.",
     [["curve", "Recent prices"], ["model", "Regression per market"], ["trade", "Trade the predicted gap"]], "both",
     "The model lost in both periods, by $1.20/MWh and then $0.34/MWh.", "Price history alone gave no usable forecast of the next day's gap. Later tests added weather.")]:
    a, b = Q["price_rules"][r]["sel"], Q["price_rules"][r]["test"]
    add(id, "US", name, claim, chain, ["ok" if r == "r1" else "na", "fail"], reason, "failed", result, learnt, ["2022 and 2023", US1[1]], P3, PR32, a["t"], b["t"],
        [mwh(a["per_mwh"]), mwh(b["per_mwh"])], years=dict(unit="$/MWh", label="Unseen result by market, $/MWh", values=b["hubs"]))
a = Q["forecast"]
add("us-forecast-errors", "US", "Demand forecast errors",
    "Grid operators misjudge demand in predictable ways. A better weather model should show when real-time prices will differ from day-ahead.",
    [["thermo", "Weather forecast at 06:00"], ["model", "Predict the operator's error"], ["trade", "Buy or sell day-ahead"]], ["ok", "fail"], "days", "failed",
    "The operators' errors were partly predictable, but profit was $0.40/MWh and fell to −$0.11/MWh without the best five days.",
    "A better demand forecast is not a better price forecast.", US1, P3, PR32, r2(a["sel"]["t"]), r2(a["test"]["t"]), [mwh(a["sel"]["net"]), mwh(a["test"]["net"])],
    list(a["versions"].values()), list(a["versions"]).index(a["best"]))
a = Q["second"]; cum, path = 0, []
for n, (d, v) in enumerate(a["daily"]):
    cum += v
    if n % 7 == 6 or n == len(a["daily"]) - 1: path.append([d, round(cum)])
add("us-load-error", "US", "Demand errors, second test",
    "The first test was narrowed to the two markets where demand errors mattered most: Texas and New England.",
    [["thermo", "Weather forecast at 06:00"], ["model", "Predict the operator's error"], ["trade", "Trade Texas and New England"]], ["ok", "fail"], "days", "failed",
    "Profit was $1.13/MWh over 544 unseen days, and −$0.07/MWh without the best five.",
    "In Texas the predictable part of the error had no measurable effect on price. Only the surprise did.",
    ["Jul 2022 to 23 Jun 2025", "24 Jun 2025 to 19 Dec 2026"], P3, PR32, r2(a["sel"]["t"]), r2(a["test"]["t"]), [mwh(a["sel"]["net"]), mwh(a["test"]["net"])],
    path=dict(unit="$", label="Profit on unseen data, 1 MW, after costs", points=path))
a = Q["congestion"]
add("us-congestion", "US", "Congestion between hubs",
    "Full power lines split a market into cheap and dear areas. Wind and weather forecasts should show which lines fill up.",
    [["wind", "Windy region forecast"], ["cable", "Line to the city fills up"], ["trade", "Buy one hub, sell the other"]], ["na", "fail"], "noise", "failed",
    "The best of seven versions passed its selection period. On 17 paths in unseen data it lost $0.84/MWh.",
    "With seven versions, one will often look good by chance. The other six had t-statistics of 0.6 or lower.", US1, P3, PR32, r2(a["sel"]["t"]), r2(a["test"]["t"]),
    [mwh(a["sel"]["net"]), mwh(a["test"]["net"])], list(a["versions"].values()), list(a["versions"]).index(a["best"]))
a = Q["winter"]; cum, path = 0, []
for d, v in a["daily"]:
    cum += v; path.append([d, cum])
add("us-winter-stress", "US", "Winter stress",
    "Extreme cold freezes gas wells and trips plants. Buying day-ahead before the coldest days should pay when real-time prices jump.",
    [["snow", "Coldest 5% of days"], ["plant", "Plants and gas wells fail"], ["trade", "Buy day-ahead, sell real-time"]], ["na", "fail"], "days", "failed",
    "Winter Storm Elliott made $74.6k on 23 and 24 December 2022. The other 175 cold days lost $101.5k.",
    "The position behaves like insurance: small losses on most cold days and one large gain.", ["None, one fixed rule", "177 cold days, 2021 to 2025"], P3, PR32,
    None, r2(a["t"]), ["", mwh(a["net"])], path=dict(unit="$", label="Profit over the cold days, 1 MW per market", points=path))
add("us-spp", "US", "California rule in the central US",
    "The day-ahead selling rule that worked in California should also work in the central US market (SPP), its second-best market in the search.",
    [["model", "Rule fixed in California"], ["wind", "Applied to the central US"], ["trade", "Sell selected hours day-ahead"]], ["na", "fail"], "noise", "failed",
    "Profit fell from $2.03/MWh in the search period to $0.11/MWh on unseen prices, and to −$0.21/MWh without the best five days.",
    "The search result was the best of about 250 versions. A strategy has to be proved in each market separately.",
    ["Jan 2022 to 23 Jun 2025", "24 Jun 2025 to 19 Dec 2026"], P3, PR32, 4.2, r2(Q["spp"]["t"]), ["+$2.03/MWh", mwh(Q["spp"]["net"])])  # NOTE: search figures from us-power/README.md
S = load("failed-research/us-ideas/results.json")
W = load("failed-research/inputs/us-gas-weather-rule.json")


def us(key, id, name, claim, chain, links, reason, status, result, learnt, periods, sel, sp, u, ylab):
    s = S[key]
    add(id, "US", name, claim, chain, links, reason, status, result, learnt, periods, "t of 2, both halves in profit", TREE + "failed-research/us-ideas",
        sel, r2(s["t"]), [sp, per(s["net"], "$", u)], years=dict(unit="$/" + u, label=ylab, values={k: v for k, v in s["years"].items() if v is not None}) if len(s["years"]) > 1 else None)


# NOTE: search-period figures from failed-research/us-ideas/RULES.md
us("1 Texas reserves", "texas-reserves", "Texas reserves",
   "Texas has sold standby capacity day-ahead and in real time since December 2025. The day-ahead price may include a premium that can be sold and bought back.",
   [["shield", "Buyers want standby early"], ["curve", "Day-ahead reserve costs more"], ["trade", "Sell reserve, buy it back"]], ["na", "open"], "open", "near",
   "Profit was $0.64/MW per hour at t 1.94, just under the pass mark of 2. It falls to $0.09 if the assumed cost is doubled. July and August lost money.",
   "The market is one year old. A log of new prices would settle it.", ["Dec 2025 to Mar 2026", "Apr to 19 Dec 2026"], 1.9, "+$2.07/MW", "MW", "")
us("3 Gas-day seam", "gas-day-seam", "Gas-day seam",
   "The gas day starts at 10:00, so early hours burn yesterday's gas and later hours today's. Bidders may price the whole day on the new gas.",
   [["clock", "Gas day changes at 10:00"], ["flame", "Two gas prices in one power day"], ["trade", "Trade morning against evening"]], ["na", "fail"], "days", "failed",
   "Profit was $2.20/MWh on 83 days, and −$0.67/MWh without the best five. The second half lost money.",
   "Price jumps above 30% are too rare to test the idea on New England winters alone.", ["Winters 2021 to 2023, 2025", "Winters 2014, 2017 to Mar 2020"], 1.8, "+$4.04/MWh", "MWh", "Unseen result by year, $/MWh")
us("2 Neighbour price", "neighbour-price", "Neighbour price",
   "New York publishes its day-ahead price before New England's auction closes. A New England price far above it should be too high.",
   [["calendar", "New York publishes first"], ["cable", "Shared border links the prices"], ["trade", "Sell New England when dear"]], ["na", "fail"], "noise", "failed",
   "The rule lost $0.39/MWh on six unseen years. It made $3.12/MWh on 2025 and 2026, but those prices had been used by earlier tests.",
   "The recent result may be a real change in the market or the general premium. Only new prices can separate the two.", ["2021 to 2023, early 2025", "2014, 2017 to Sep 2020"], 0.9, "+$0.64/MWh", "MWh", "Unseen result by year, $/MWh")
us("4 Fear memory", "fear-memory", "Fear memory",
   "After a price spike, buyers remember it and overpay day-ahead for a few days. After a calm spell they underpay.",
   [["spike", "Real-time price spike"], ["shield", "Buyers overpay for days"], ["trade", "Sell after spikes, buy after calm"]], ["na", "fail"], "noise", "failed",
   "The best of 18 versions had t 2.5 in the search period. Over 15 unseen years it lost $0.28/MWh.",
   "Older data is a strong check. A true habit of buyers would show in most of 15 years, and it was positive in seven.", ["Jul 2021 to Jun 2025", "2006 to Sep 2020"], 2.5, "+$3.30/MWh", "MWh", "Unseen result by year, $/MWh")
us("5 Weekend gas", "weekend-gas", "Weekend gas package",
   "Friday's gas price covers the whole weekend, when demand is low. It may be too cheap compared with Monday.",
   [["calendar", "Weekend sold as one block"], ["tank", "Low weekend demand"], ["trade", "Buy Friday, sell Monday"]], ["na", "fail"], "both", "failed",
   "No version made money in the search period. The unseen period lost $0.11 per MMBtu.",
   "The weekend discount was smaller than the assumed cost of $0.05 per MMBtu.", ["1997 to 2011", "2012 to Dec 2026"], -0.1, "−$0.01/MMBtu", "MMBtu", "Unseen result by year, $/MMBtu")
add("us-gas-weather", "US", "Weather forecast changes and gas",
    "When the six-day US forecast turns colder, gas futures should keep rising for several days.",
    [["snow", "Forecast turns colder"], ["flame", "Heating demand rises"], ["trade", "Buy gas futures for five days"]], ["ok", "fail"], "days", "failed",
    "The rule made 35.9% net over 27 months, but −0.3% without its best five days. One contract expiry on 27 January 2022 gave 13.8%.",
    "The t-statistic was 1.20 against a pass mark of 1.65. The pass rules, written first, stopped a lucky month being reported as a strategy.",
    ["Dec 2009 to 2018, not shown", "Jan 2022 to 5 Apr 2024"], "t of 1.65, profit without the best five days", TREE + "failed-research/us-gas-weather-rule", None, W["t"], ["", "+35.9%"],
    path=dict(unit="%", label="Cumulative net return on unseen data", points=W["cumulative_net_pct"]))
# NOTE: regression of Friday's futures move on the storage surprise, 306 reports 2016 to 2021, robust standard errors
add("storage-report", "US", "Day after the storage report",
    "The weekly storage report moves gas futures on Thursday. The move should continue on Friday as slower traders react.",
    [["tank", "Storage differs from expected"], ["spike", "Price moves on Thursday"], ["trade", "Follow the move on Friday"]], ["ok", "fail"], "price", "failed",
    "A one standard deviation surprise moved the price by 0.46% on Thursday (t 2.8). Friday's move was 0.07% in the opposite direction.",
    "The report is priced in within the day, so it is useful for risk and not for a follow-on trade.", ["None", "306 reports, 2016 to 2021"], "Measurable Friday move", GH + "tree/main/us-gas", None, -0.44, ["", "No follow-through"])

# ------------------------------------------------------------------ Europe
ED, EU = load("failed-research/europe-ideas/results/dev.json"), load("failed-research/europe-ideas/results/unseen.json")


def eu(n, id, name, claim, chain, links, reason, result, learnt, periods=("2021 to 2024", "2025")):
    c = ED["chosen"][n]; vs = {k: v for k, v in ED["versions"].items() if k.startswith(n + "|")}
    add(id, "Europe", name, claim, chain, links, reason, "failed", result, learnt, list(periods), "t of 2.8", TREE + "failed-research/europe-ideas",
        ED["versions"][c]["t"], EU[c]["t"], [per(ED["versions"][c]["net_per_unit"], "€", "MWh"), per(EU[c]["net_per_unit"], "€", "MWh")], [v["t"] for v in vs.values()], list(vs).index(c))


eu("1", "switched-off-sunshine", "Switched-off sunshine",
   "Dutch solar owners switch off when the day-ahead price is negative. Too many may do so, which leaves the grid short.",
   [["sun", "Price goes negative"], ["plant", "Too much solar switches off"], ["trade", "Buy day-ahead, settle at imbalance"]], ["na", "fail"], "both",
   "All four versions lost in the selection period. The unseen year made €397 in total over 20 days, at t 0.21.", "Dutch settlement charges a different price for surplus and shortage, so being right on direction is not enough.")
eu("2", "swiss-early-opinion", "Swiss early opinion",
   "The Swiss auction publishes about an hour before the French one closes. A French price far from the Swiss one is more likely to be wrong.",
   [["calendar", "Swiss price at 11:10"], ["cable", "Compare with France at 12:00"], ["trade", "Trade France towards the Swiss price"]], ["na", "fail"], "noise",
   "The best of 12 versions made money in 2022, 2023 and 2024. It then lost in nine of twelve months of 2025, €33.2k in total.", "This was the largest fall from selection to unseen data. A loss at t −3.4 suggests the market changed, not only bad luck.")
eu("3", "gas-hour-breadth", "Gas-hour breadth",
   "When more hours in more countries clear above the fuel cost of a gas plant, more gas is being burned than the gas market expects.",
   [["map", "Nine power markets"], ["flame", "More hours set by gas plants"], ["trade", "Buy European gas futures"]], ["na", "fail"], "noise",
   "Most of the selection profit came from 2022, when gas prices were extreme. The unseen result was zero.", "One extreme year can carry a whole search. Results without 2022 should be checked first.", ("2019 to 2024", "Jan 2025 to Apr 2026"))
eu("4", "tired-reactors", "Tired reactors",
   "French reactors turned down at midday for solar are slow to return, so the evening should run short.",
   [["sun", "Reactors cut at midday"], ["plant", "Slow return by evening"], ["trade", "Buy the evening hours"]], ["na", "fail"], "noise",
   "Profit was €0.83/MWh on 29 unseen days, with t 0.06. A small edge cannot be ruled out, but there is no evidence of one.", "The rule traded too rarely to be tested in one year.")
eu("5", "cornered-grid", "Cornered grid",
   "When the Dutch price separates from the German one the border is full, so Dutch shortages cannot be covered from Germany.",
   [["cable", "Border with Germany is full"], ["spike", "Dutch shortage has no help"], ["trade", "Buy day-ahead, settle at imbalance"]], ["na", "fail"], "both",
   "All six versions lost in the selection period. The reversed trade also lost.", "Holding any untimed Dutch imbalance position lost €11 to €18/MWh in 2025, in either direction. A signal has to beat that first.")

# ------------------------------------------------------------------ other commodities
CF = load("failed-research/commodity-ideas/results/frozen.json")
CU = load("failed-research/commodity-ideas/results/unseen.json")
CD = list(csv.DictReader(open(HERE / "commodity-ideas/results/unseen_daily.csv")))
CT = list(csv.DictReader(open(HERE / "commodity-ideas/results/training.csv")))


def cumulative(rows, step):
    """Running sum in %, one point every `step` rows, and the sum for each year. rows: (date, return)."""
    pts, years, c = [], {}, 0.0
    for k, (d, v) in enumerate(rows):
        c += 100 * v
        years[d[:4]] = years.get(d[:4], 0) + 100 * v
        if k % step == 0 or k == len(rows) - 1: pts.append([d, round(c, 2)])
    return pts, {y: round(v, 2) for y, v in years.items()}


def com(key, id, name, claim, chain, links, reason, status, result, learnt, start):
    v = str(tuple(tuple(x) if isinstance(x, list) else x for x in CF[key]["version"])); vs = [r for r in CT if r["idea"] == key]
    pts, years = cumulative([(r["DATETIME"], float(r[key] or 0)) for r in CD], 10)
    pct = lambda x: ("−" if x < 0 else "+") + f"{abs(x):.1f}% a year"
    add(id, "Commodities", name, claim, chain, links, reason, status, result, learnt, [start + " to 2014", "2015 to Mar 2024"], "t of 2, profit at double cost, profit without best five days",
        TREE + "failed-research/commodity-ideas", CF[key]["training"]["t"], CU[key]["t"], [pct(CF[key]["training"]["net_per_year_pct"]), pct(CU[key]["net_per_year_pct"])],
        [float(r["t"]) for r in vs], [r["version"] for r in vs].index(v),
        path=dict(label="Profit on unseen data, sum of daily returns", unit="%", points=pts), years=dict(unit="%", label="Unseen profit by year, after costs", values=years))


com("cattle", "feedlot-storms", "Feedlot storms", "Cattle fed outdoors gain weight slowly in severe cold, so less beef arrives over the following weeks.",
    [["snow", "Harsh winter on the plains"], ["cow", "Cattle gain weight slowly"], ["trade", "Buy live cattle futures"]], ["na", "fail"], "noise", "failed",
    "The best version made 0.6% a year in training and lost 1.2% a year on unseen data.", "Eleven of the 12 versions had a training t-statistic below 0.6, so the chosen one was already an outlier.", "1990")
com("corn", "petrol-pulls-corn", "Petrol pulls corn", "Over a third of US corn becomes ethanol, whose value follows petrol. When petrol is dear against corn, ethanol plants use more corn.",
    [["pump", "Petrol dear against corn"], ["corn", "Ethanol plants use more corn"], ["trade", "Buy corn, sell soybeans"]], ["na", "open"], "open", "open",
    "The rule passed all three marks on unseen data and made a profit in every year. It lost money in training, so it is promising and not proven.", "All 12 versions lost in training, and against wheat instead of soybeans the unseen t-statistic is below 1. A second test needs prices from April 2024.", "2006")
com("sugar", "sugar-or-fuel", "Sugar or fuel", "Brazilian mills turn cane into sugar or ethanol. When oil is dear in Brazilian reais, more cane goes to fuel and sugar should catch up.",
    [["pump", "Oil dear in Brazil"], ["cane", "More cane turned into fuel"], ["trade", "Buy sugar futures"]], ["na", "fail"], "both", "failed",
    "The best version lost 0.2% a year in training and 0.1% a year on unseen data.", "All 12 versions lost in training, so the idea was unlikely to pass.", "2003")
com("diesel", "atlantic-diesel", "Cold on one side of the Atlantic", "A cold spell in the US Northeast lifts New York heating oil against European gasoil. Tankers take about two weeks to close the gap.",
    [["snow", "Cold in the US Northeast"], ["ship", "Tankers cross in two weeks"], ["trade", "Sell heating oil, buy gasoil"]], ["na", "fail"], "both", "failed",
    "The best version lost 0.5% a year in training and 0.6% a year on unseen data.", "Eleven of the 12 versions lost in training even before costs.", "1990")

KF, KU = load("failed-research/commodity-ideas/results/frozen_carbon.json"), load("failed-research/commodity-ideas/results/unseen_carbon.json")
KV = list(csv.DictReader(open(HERE / "commodity-ideas/results/training_carbon.csv")))
kpts, kyears = cumulative([(r[""], float(r["net"])) for r in csv.DictReader(open(HERE / "commodity-ideas/results/unseen_carbon_trades.csv"))], 1)
each = lambda r: ("−" if r["net_total_pct"] < 0 else "+") + f"{abs(r['net_total_pct'] / r['auctions']):.1f}% an auction"
add("carbon-auctions", "Commodities", "Carbon auctions", "California sells a large block of carbon allowances each quarter. Buyers may hold back before the sale, which would push the price down.",
    [["gavel", "Large sale each quarter"], ["carbon", "Buyers hold back"], ["trade", "Sell 20 days before the auction"]], ["na", "fail"], "noise", "failed",
    f"The best version made {KF['training']['net_total_pct'] / KF['training']['auctions']:.1f}% an auction in training, then lost {-KU['net_total_pct'] / KU['auctions']:.1f}% an auction over {KU['auctions']} unseen auctions.",
    "The four 2021 auctions gave 33 of the 39 points lost, as the price rose into them. A rule that sells a rising market needs a loss limit.", ["2013 to 2018", "Feb 2019 to Nov 2026"], "t of 2, profit at double cost, profit without best two auctions",
    TREE + "failed-research/commodity-ideas", KF["training"]["t"], KU["t"], [each(KF["training"]), each(KU)],
    [float(r["t"]) for r in KV], [[r["legs"], int(r["days"])] for r in KV].index(KF["version"]),
    path=dict(label="Profit on unseen auctions, sum of trade returns", unit="%", points=kpts), years=dict(unit="%", label="Unseen profit by year, after costs", values=kyears))

# ------------------------------------------------------------------ versions cut inside the live strategies
fams = []
ids = "ABCDEFGHI"
bt = {r["id"]: r for r in load("remit/results/backtest.json")["board"]}
rows = []
for v in ids:
    if bt[v]["status"] != "Cut": continue
    j = load(f"remit/variants/{v}/results.json"); j = j.get("results", j); tr = j.get("train_s0") or j.get("train_insample_s0") or j.get("train_ssp_s0")
    rows.append(dict(name=bt[v]["name"], idea=bt[v]["idea"], a=tr["pnl_gbp"], b=bt[v]["pnl"], why=bt[v]["why"].replace("GBP ", "£")))
fams.append(dict(id="remit", name="Power station outages (REMIT)", market="GB", cols=["Training, 2021 to 2023", "Ranking year, 2024"], unit="£", rows=rows, link="../remit.html",
    text="Seven of nine versions were cut. The machine learning versions made large profits in training by fitting errors in the price baseline, not the effect of outages."))
dec = load("imbalance/results/swarm_decisions.json"); val = {r["name"]: r for r in load("imbalance/results/leaderboard_valid.json")}
nm = dict(lgbm_recent="Trees, recent data", lgbm_main="Trees, all data", forecast_error="Forecast errors", tail_hunter="Spike hunter", persistence="Repeat the last gap (baseline)", shape="Time of day (baseline)")
fams.append(dict(id="imbalance", name="Imbalance price", market="GB", cols=["Validation, Jul to Dec 2025", "Same, £3/MWh more cost"], unit="£", link="../imbalance.html",
    rows=[dict(name=nm[k], idea=val[k]["idea"], a=val[k]["pnl_gbp"], b=val[k]["pnl_stress_gbp"], why={**dec["cut"], **dec["baselines"]}[k]) for k in nm],
    text="Six of seven versions were cut or kept only as baselines. Trading cost decided most of the results: repeating the last gap traded about 6,000 times in six months."))
WN = dict(gbm_spread="Boosted trees", peak_momentum_short="Peak, wind revised up", ridge_spread="Linear model", momentum_follow_short="Follow the wind revision", cold_calm_peak_short="Cold, calm evenings",
    revision_mid_to_sip="Late forecast revision", baseline_fade="Fade extreme wind", nowcast_error_mid_to_sip="Forecast error today", intraday_fair_limit="Fair value limit order", steep_curve_fair_limit="Steep supply curve",
    tight_evening_short="Tight evenings", supply_curve_limit="Supply curve limit order", control_fwd_reversal="Reversal, no weather (control)", gas_cold_rally_fade="Fade gas after cold", fair_value_drift="Fair value drift",
    fair_value_level="Fair value level", ridge_weather_wf="Linear model, weather", ridge_noweather_wf="Linear model, no weather (control)", recent_weather_fade="Fade recent weather", winter_weather_gap_fade="Winter weather fade", spot_anchor_gap_fade="Fade the spot anchor")
cap = lambda s: s[0].upper() + s[1:]
def fam(p): return [dict(name=WN[r["name"]], idea=r["thesis"], a=r["train"]["pnl_gbp"], b=r["validation"]["pnl_gbp"], hold=(r.get("holdout") or {}).get("pnl_gbp"), why=cap(r["reason"])) for r in load(p)["variants"] if r["status"] == "cut" or r.get("holdout")]
da = [r for f in ("leaderboard", "leaderboard3") for r in load(f"weather-fade/day-ahead/results/{f}.json")["variants"] if r["status"] == "cut"]
fams.append(dict(id="weather-day-ahead", name="Day-ahead weather fade", market="GB", cols=["Training, to Dec 2025", "Validation, Jan to Jun 2026"], unit="£", link="../weather-fade-day-ahead.html",
    rows=[dict(name=WN[r["name"]], idea=r["thesis"], a=r["train"]["pnl_gbp"], b=r["validation"]["pnl_gbp"], why=cap(r["reason"])) for r in da],
    text="Twelve of 14 versions were cut. The original idea, fading extreme wind forecasts, lost in both periods. Training starts in 2024 for the first eight and in October 2021 for the last four."))
fr = fam("weather-fade/forward/results/leaderboard.json")
for r in fr:
    if r["hold"] is not None: r["why"] = f"Passed validation, then made {money(r['hold'])} on 2025 and 2026" if r["hold"] > 0 else f"Passed validation, then lost £{abs(r['hold'])/1e6:.2f}m on 2025 and 2026"
fams.append(dict(id="weather-forward", name="Quarter-ahead weather fade", market="GB", cols=["Training, May 2022 to 2023", "Validation, 2024"], unit="£", link="../weather-fade-forward.html", rows=fr,
    text="All nine versions failed, including two controls without weather. Two passed validation and failed on the 2025 and 2026 hold-out. The position was 10 MW of power for a quarter, so figures are larger."))

both = [i for i in ideas if i["sel"] is not None and i["sel"] >= 1.5 and i["uns"] is not None]
LESSONS = [
    ("The best of many versions looks better than it is", f"{len(both)} ideas had a t-statistic of 1.5 or more when versions were selected, {sum(i['sel'] for i in both)/len(both):.1f} on average. On unseen data the average was {sum(i['uns'] for i in both)/len(both):.1f}."),
    ("The energy crisis hides weak ideas", "The reversed cold fleet, grid clock and gas-hour breadth trades earned most of their profit in 2021 and 2022. Results should be checked without those years first."),
    ("A real effect is not a trade", "Missing wind does raise gas burn, and missing panels do make the solar forecast too low. In both cases there was no price move left to trade."),
    ("Five days can make a strategy", "The US gas weather rule returned 35.9%, and −0.3% without its best five days. This check is now a pass mark."),
    ("Cost comes before signal", "An untimed 1 MW imbalance position in 2025 lost €5 to €10/MWh in France and €11 to €18/MWh in the Netherlands, in either direction. A signal has to beat that before it earns anything."),
    ("Writing the rule first works", "Rules, costs and pass marks were fixed before scoring. Several of these ideas could have been reported as profitable by moving a threshold afterwards."),
]
out = dict(lessons=LESSONS, updated="25 December 2026", reasons=[dict(id=a, name=b, text=c) for a, b, c in REASONS], ideas=ideas, families=fams,
    stats=dict(ideas=len(ideas), unsettled=sum(i["status"] != "failed" for i in ideas), cut=sum(len(f["rows"]) for f in fams), strong=len(both), strong_sel=round(sum(i["sel"] for i in both) / len(both), 1),
               strong_uns=round(sum(i["uns"] for i in both) / len(both), 1), strong_held=sum(i["uns"] >= 2 for i in both)))
assert len({i["id"] for i in ideas}) == len(ideas)
p = ROOT / "docs/failed-research/data"; p.mkdir(exist_ok=True)
text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
text = re.sub(r"(?<=[ (>])-(?=[£$€]?\d)|(?<=\")-(?=[£$€])", "−\u2060", text)  # typographic minus that cannot wrap in text; JSON numbers are untouched
(p / "research.json").write_text(text)
print(out["stats"], [(r["id"], sum(i["reason"] == r["id"] for i in ideas)) for r in out["reasons"]])
