# Older-year test of the frozen version: plan

Written 26 December 2026, before any profit on these years was computed. Files were checked by row counts and price ranges only.

**What is tested.** `strategy.py`, `run` and `positions`, as chosen on 2018-2021: the nine sparse books plus half a constraint-forecast book, live nodes only.

**Years scored: 1 January 2012 to 31 December 2017.** Nobody in the project has computed a profit for this rule on them. Why 2012:
- Real-time constraint files hold usable rows from January 2010. The constraint model needs at least two years of training, which is what it had for 2018.
- Prices reach back to April 2005. They would allow the sparse books alone to be tested earlier, but that is a different rule.
- 2016 and 2017 were loaded in the first phase as history for fitting. They were never scored in it, as far as its log shows. They are reported separately as well.

**Forced changes**
1. Before 2016 the saved price panel holds the full gap (day-ahead minus real-time price), not congestion plus loss. Supply equals demand, so the energy part cancels. If an order does not fill, the full price gap is what the open MW earns.
2. Before 2016 real-time congestion alone is used to learn the shift factors, not congestion plus loss, because the loss part was not saved.
3. Before 2015 constraints carry no number. The line and outage text is the key. Where the same text later has a number, that number is used.
4. The dead-node mask comes from public bids. MISO's reports for these years are not online.
5. Before March 2015 the day-ahead price file is `da_lmp`, which has no ex-ante and ex-post split.
6. Before December 2013 the southern region was not in MISO. Nodes join after 30 days or more of prices, as the rule already demands.

**Cost.** $0.25 a MWh on every filled MWh, stress $0.35. Charges in those years were not looked up. Guarantee charges on virtual trades were higher in some of those years than now, so $0.35 matters.

**Score to report, once.** Net, net per MWh, t (Newey-West, 5 lags), net by year, net at $0.35, net without the best five days, both halves. Mark: t of 2.5 or more, the family mark in `../RULES.md`. Also shown, not judged: the sparse books alone and the constraint book alone.

**Caution.** Fewer traders competed then: about 6,000 MW of virtual trades cleared an hour in 2013 against 23,000 MW in 2024. A profit shows that the effect existed, not that it still pays.

**Note added 03:03 UTC, before any older-year result was seen.** A first run was started and stopped by hand with nothing printed. The repeatability test had just shown that 2.8% of MW changed when later files were removed. The cause was an average in the risk model that divided by all nodes in the download, not by nodes priced that day. A node not yet in the files could also be picked. Both were fixed, and an order at a node with no price that day now counts as not filled. The version was frozen again and the test run once.
