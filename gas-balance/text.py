"""Wording of the page. Numbers are filled in from the results files, so the text cannot drift from the test."""
import pandas as pd

MCM = 11.0


def sig(v):
    return f"{v:+.1f}".replace("-", "−")


def TEXT(t, last, ys):
    full = [y for y in ys if "<br>" not in y["name"]]
    a, b = full[0], full[-1]
    sup = lambda y: {k: y[k] for k in ("fields", "norway", "lng", "import")}
    tot = lambda y: sum(sup(y).values())
    st = t.storage_stock / MCM
    d = st.last_valid_index()
    ago = st[:d - pd.Timedelta(days=365)].dropna()
    rough = t.stock_rough / MCM
    lng = t.lng_stock[:d].dropna().iloc[-1] / MCM
    empty = rough.dropna().iloc[-1] < 1
    zero = rough[rough > 1].index[-1] if (rough > 1).any() else None
    word = lambda x, y: f"{abs(x - y):.1f} billion cubic metres {'less' if x < y else 'more'}"
    return {
        "history": f"In {b['name']} UK and Norwegian fields supplied {100 * (b['fields'] + b['norway']) / tot(b):.0f}% of the gas entering the network and LNG {100 * b['lng'] / tot(b):.0f}%. "
                   f"Power stations burned {word(b['power'], a['power'])} than in {a['name']}, and homes and businesses used {word(b['ldz'], a['ldz'])}. Metered flows run to {last:%-d %B %Y}.",
        "stocks": f"On {d:%-d %B %Y} the UK held {st[d]:,.0f} million cubic metres in storage, against {ago.iloc[-1]:,.0f} a year earlier, and {lng:,.0f} in LNG tanks. "
                  + (f"Rough, the largest store, has been empty since {zero:%B %Y}. " if empty and zero is not None else "") + f"Average demand so far this winter is {t.demand[f'{d.year - (d.month < 7)}-10-01':].mean() / MCM:.0f} a day.",
    }


def test_text(S):
    D, P, G, F, W = S["demand"], S["parts"], S["price_surprise"], S["price_forecast"], S["power_price"]
    m = lambda v: f"{v / MCM:.1f}"
    marks = dict(S["marks"])
    out = [
        ["Balance", marks["Balance"], f"{S['balance']['unexplained_pct']:.1f}% of demand is left unexplained on an average day. The mark was under 2%."],
        ["Demand", marks["Demand"], f"Average error {m(D['own'])} million cubic metres, National Gas {m(D['national_gas'])}, on average demand of {D['mean'] / MCM:.0f}. t of the difference {sig(D['t_own'])}."],
        ["Demand, both averaged", marks["Demand, both averaged"], f"Averaging both forecasts gives {m(D['average'])}. t {sig(D['t_average'])}. The mark was above 2."],
        ["UK and Norwegian fields", marks["Inflexible supply"], f"Error {sig(-S['fixed_gain_pct'])}% against the last known value. The mark was −3%."],
        ["LNG, storage and continent together", marks["Flexible supply"], f"Error {sig(-S['flex_gain_pct'])}% against the last known value. The mark was −10%."],
        ["80% range", marks["Range"], f"The range held {S['range']['inside_pct']:.0f}% of days. The mark was 75% to 85%."],
        ["Gas price", marks["Gas price"], f"Each 10 million cubic metres needed above forecast came with a {sig(G['unseen']['surprise'][0] * MCM / 10)}% gas price move on the day, t {sig(G['unseen']['surprise'][1])}."],
        ["Trade test", marks["Trade test"], f"The forecast change in need did {'' if marks['Trade test'] else 'not '}predict the next price move at the project's mark, t {sig(F['unseen']['change'][1])} against 3.2."],
        ["Power price", marks["Power price"], f"Tightness added to gas cost, wind and demand: {sig(W['unseen']['tight'][0])} £/MWh for each extra tenth of flexible supply in use, t {sig(W['unseen']['tight'][1])}."]]
    n = sum(x[1] for x in out)
    better = 100 * (1 - D["own"] / D["national_gas"])
    lede = (f"The model was fitted on earlier days, its settings were chosen on October 2024 to September 2025, and the result was scored once on 1 October 2025 to 30 December 2026. {n} of 9 marks were met. "
            f"Its demand forecast was {abs(better):.0f}% {'more' if better > 0 else 'less'} accurate than the one National Gas publishes at the same hour.")
    return {"marks": out, "lede": lede}


def price_text(S, E):
    G, F, W = S["price_surprise"], S["price_forecast"], S["power_price"]
    ten = lambda v: sig(v * MCM / 10) + "%"                        # per 10 million cubic metres, from per 100 GWh
    e = {k: v["surprise"]["surprise"] for k, v in E.items()}
    b, gap = E["all"]["by_source"], E["all"]["gap_by_use"]
    tt = E["all"]["surprise"]
    follow = tt["ttf"][0] + tt["ttf_1"][0] + tt["ttf_2"][0]
    lede = (f"The UK gas price mostly follows the European one. With that taken out, each 10 million cubic metres needed above forecast lifted the UK price by {e['all'][0]:.1f}%. "
            f"On the {gap[-1][1]} days when more than half of the flexible supply was in use, the UK price stood {gap[-1][2]:.0f}% above its usual gap to Europe. "
            f"£1 on the fuel cost of a typical gas plant moved the daily power price by £{W['unseen']['gas'][0]:.2f}.")
    table = [
        ["How closely does the UK gas price follow Europe?", f"A 1% move in the European month-ahead price came with {follow:.1f}% on the UK daily price within two days. The whole explanation accounts for {100 * tt['r2']:.0f}% of daily moves."],
        ["Does a surprise in need move the gas price?", f"With the European move taken out, {sig(e['all'][0])}% for each 10 million cubic metres, t {sig(e['all'][1])}. October 2023 to September 2025: {sig(e['before'][0])}%, t {sig(e['before'][1])}. October 2025 to December 2026: {sig(e['unseen'][0])}%, t {sig(e['unseen'][1])}."],
        ["Was that in the test?", f"No. The test left Europe out, found {ten(G['unseen']['surprise'][0])} with t {sig(G['unseen']['surprise'][1])}, and failed its mark. The European price was added afterwards, so this result needs new days to confirm it."],
        ["Which surprise matters?", f"Homes and businesses {sig(b['ldz'][0])}%, t {sig(b['ldz'][1])}. Fields {sig(b['supply'][0])}%, t {sig(b['supply'][1])}. Power stations {sig(b['power'][0])}%, t {sig(b['power'][1])}."],
        ["Does the forecast predict the next price move?", f"{'Yes' if abs(F['unseen']['change'][1]) > 3.2 else 'Not at the mark'}. t {sig(F['unseen']['change'][1])}, and {sig(F['before']['change'][1])} in the two years before. The mark is 3.2. Part of the move has already happened when the forecast is made, and the daily average price is not itself a product that can be bought."],
        ["How does gas reach the power price?", f"£1 on the fuel cost of a typical gas plant moved the daily power price by £{W['unseen']['gas'][0]:.2f}, t {sig(W['unseen']['gas'][1])}. A typical plant turns 49% of the gas into power."],
        ["Does tightness lift the power price any further?", f"Not shown. {sig(W['unseen']['tight'][0])} £/MWh for each extra tenth of flexible supply in use, after gas cost, wind and demand, t {sig(W['unseen']['tight'][1])}. In the two years before: {sig(W['before']['tight'][0])}, t {sig(W['before']['tight'][1])}. Only {W['tight_only']['days']} days in the test used more than half of the flexible supply."]]
    n = ["Exporting", "Under 10%", "10 to 20%", "20 to 30%", "30 to 50%", "Over 50%"]
    return {"lede": lede, "table": table, "note": "October 2023 to December 2026, with the European move taken out. Need is demand less UK and Norwegian fields. Forecast made the afternoon before.",
            "gap": [{"n": a, "k": g[1], "v": g[2]} for a, g in zip(n, gap)], "gap_note": "Share of LNG, storage and continental supply in use that day. The gap to Europe is compared with its middle value over the 61 days around each date."}


def method_text(S, W):
    K = W["check"]
    ins = [f"{100 * k['inside_90']:.0f}% of days in {k['winter']}" for k in K]
    ins = ", ".join(ins[:-1]) + " and " + ins[-1]
    return {"steps": [
        ["Add up every flow", "Every meter where gas enters or leaves the main network is grouped by source and use for each gas day. The two sides are compared to check that nothing is missing."],
        ["Forecast demand", "Homes and small firms follow a weather index in 13 regions. Power stations follow demand less wind and solar from the weather engine. Industry and Ireland follow their recent level."],
        ["Forecast the fields", "UK and Norwegian fields are hard to turn up. Their flow is forecast from the last metered value, recent averages and the season."],
        ["Find the gap", "Demand less field supply is what LNG, storage and the continental pipelines must cover. How they share it is fitted to past days."],
        ["Check the limits", "Each flexible source has a most it can give: tank stock for LNG, stock and pump rate for storage, pipe size for the continent. What is left over is the spare supply."],
        ["Run the winter", f"The rest of the winter is run day by day with the weather of each winter since 1975/76. On three earlier winters the storage range held {ins}. It was set to hold 90%."]],
        "limits": [
            "The European gas price is not in the model. It moves the UK price more than UK demand does. The price effect in the what-if tool is only the UK part, comes from an extra study made after the test, and is an average of all days, so it understates very tight ones.",
            "Spare supply assumes that LNG can reach 150 and the continent 83 million cubic metres a day, as in the National Gas Winter Outlook 2025. In a cold spell across Europe both could be lower.",
            "St Fergus takes UK and Norwegian gas through the same terminals and the published flows do not separate them, so all of it is counted under other fields.",
            "In the winter runs, a store that falls below its usual level draws in more LNG and pipeline gas over 30 days. That speed, and how far stocks can drift from usual, were chosen on winters 2023/24 and 2024/25. Winter 2025/26 is not a clean check, because an error in how the empty Rough store was counted was found and corrected after seeing it.",
            "A day short of gas in the winter runs means the sources ran out before any response. In practice higher prices and cuts to power station and industrial use would come first.",
            "The oldest weather was moved to today's climate with a straight-line trend. Wind is drawn from recent winters, so a cold spell in an old year does not carry the wind of that year.",
            "The what-if tool changes one day at a time and does not carry the change into the next day.",
            "National Gas keeps five years of history, so the model has seen five winters and none as cold as 2010/11."]}
