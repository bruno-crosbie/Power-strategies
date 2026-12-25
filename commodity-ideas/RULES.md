# Five wider commodity ideas: rules fixed before testing

Written 2026-12-25, before any profit was calculated. "Unseen" data is scored once, after the version is frozen in `results/frozen.json`.

## Shared method
- Training data ends 31 December 2014 for ideas 1 to 4. Unseen data is 2 January 2015 to 28 March 2024, where the price file ends. Idea 5 trains on 2013 to 2018 and is scored on 2019 to November 2026.
- Ideas 1 to 4: the signal is read each Wednesday using closing prices up to that day and weather up to the day before. The trade is done at Thursday's close. Positions are scaled to 10% yearly volatility from the last 60 days, with at most 3 times capital per leg.
- Pairs are equal in money: long one leg, short the other.
- Costs: half the bid-offer spread plus commission for every side traded, including both sides of each futures roll. Figures come from the price source's own cost table.
- Each idea has at most 12 versions. The version with the highest training t-statistic after costs is frozen. No other choice is allowed.
- t-statistics use daily profit with a Newey-West correction (10 lags). Idea 5 uses one profit figure per auction.

## Pass marks on unseen data (all three needed)
1. t-statistic after costs of at least 2.0.
2. Still profitable with costs doubled.
3. Still profitable without its best 5 days (idea 5: without its best 2 auctions).

With 20 ideas tested across the project, a t-statistic of 2.8 is the level that luck alone would rarely reach (5% chance across all 20, one-sided). A pass between 2.0 and 2.8 is reported as "promising, not proven".

## The ideas
1. **Feedlot storms (live cattle).** Cattle fed outdoors in Kansas, Nebraska and Texas gain weight slowly in wind chill or freezing mud, so less beef arrives over the following weeks. Buy live cattle after an unusually harsh spell, sell after a mild one, November to April. Versions: wind chill or mud; 20, 40 or 60 days; cattle alone or against feeder cattle.
2. **Petrol pulls corn.** Over a third of US corn becomes ethanol, whose value follows petrol. When petrol is dear against corn and natural gas, plants run harder and use more corn. Buy corn when the plant margin is high. Versions: margin against its last 250 or 500 days, or its 20 or 60 day change; corn alone, against soybeans, or against wheat. Training starts 2006.
3. **Brazil's sugar or fuel switch.** Brazilian mills turn cane into sugar or ethanol. When oil in Brazilian reais outruns sugar, more cane goes to fuel and sugar should catch up. Only in the crushing season, April to November. Versions: gap to sugar or oil move alone; crude or petrol; 20, 40 or 65 days. Training starts 2003.
4. **Cold on one side of the Atlantic (diesel).** A cold spell in the US Northeast relative to north-west Europe lifts New York heating oil against European gasoil. Tankers take about two weeks to cross, so the gap should then close. After relative US cold, sell heating oil and buy gasoil, October to March. Versions: 10 or 20 day spell; 0, 7 or 14 days' wait; with or without requiring that the price gap moved with the cold.
5. **California carbon auctions.** Each quarter the state sells a large block of allowances. Buyers may hold back or hedge before it, pushing the price down, and the price may recover after. Versions: sell before, buy after, or both; 5, 10 or 20 trading days. Costs 0.15% per side and 3% yearly financing on longs.

## Data
- Futures: daily prices to 28 March 2024 from the public `robcarver17/pysystemtrade` repository (GPL v3). Its author collects them from a broker and Barchart, so rights to the underlying prices are uncertain. They are used for private testing only and are not copied here.
- Weather: NOAA GHCN-Daily station records.
- Carbon: California ISO greenhouse gas allowance price index (OASIS). Auction dates: California Air Resources Board.
