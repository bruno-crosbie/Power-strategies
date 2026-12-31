# Older-year tests: plan fixed before any profit on older years was computed (25 December 2026)

Mark for each score: t of 2.5 or more (monthly net profit, Newey-West, 1 lag), as in ../RULES.md. One score each. Older markets were less competitive, so a pass shows the effect was real, not that it still pays.

## A. New England, `ne_ftr_book` (main test)
- **Months scored:** March 2014 to September 2020, 79 months. First month is the earliest with the twelve months of node payouts that the rule asks for. Data stop at October 2020, where the search began.
- **Rule:** `../../newengland/strategy.py`, imported and not edited. Same settings, same order size, same limit prices.
- **Files:** auction clearing prices and named awards from the FTR archive on www.iso-ne.com (January 2013 to September 2019) and the first-phase files (October 2019 on). Hourly day-ahead node prices are published from 23 December 2015. Before that only the published monthly average congestion by node exists (report of January 2016, covering February 2013 to January 2016).

### Forced changes
1. *Payouts before January 2016* = published monthly average congestion x class hours. The report has two decimals, so the error is up to about $2/MW a month. Checked on 2016-18 against the hourly files: median difference 0.002 $/MWh.
2. *One bet per group of like paths.* The frozen rule uses 365 days of daily payouts. Where those do not exist (orders for months before January 2017) it uses the last 12 monthly payouts with a correlation limit of 0.85. Chosen on 2021-24 because it gives the same number of orders as the daily rule (25,713 against 26,575; 44% of orders identical). Its result on 2021-24 was t 5.55 against 5.53.
3. *Later-month auctions* began with the auction of October 2019 (monitor's 2019 report, section 4.2). Earlier months have prompt-month orders only.
4. *January 2019 clearing prices* are missing from the archive (the link gives the awards file twice). Node prices are rebuilt from award prices, which are exact price differences. This prices 695 of about 1,152 nodes; orders on others count as unfilled.
5. *Start month* inside the frozen order loop is moved from October 2020 to March 2014.
6. *Double counting in the first-phase price loader.* Hourly files up to 2020 list some nodes twice, under two names. The frozen loader adds both rows and doubles the payout of about 8% of nodes. Found while checking files against the monthly report, before any older profit was computed. Older files are read with duplicates dropped. This is a data correction and not a rule change. Its effect on the first-phase search result is reported apart; 2025-26 is not touched because the files no longer have duplicates.

### Costs and funding
- Fees: $3.87 per bid and $6.18 per cleared bid, as frozen (today's rates; older rates were not looked up).
- Own price impact as frozen: $1/MW + 10% of price on every fill, and a floor on prices far below the last one.
- Funding: monitor's reports give 100% of positive payouts paid in 2015-2020 and 96.4% in 2014. Positive payouts of March to December 2014 are multiplied by 0.964. The order rule does not know this.

### Reported
Net profit, t, profit by year, double cost, without best month, halves. Also, fixed now: the part with unchanged data (January 2017 to September 2020), and the part with change 2 (March 2014 to December 2016).

## B. New England, `ne_ftr_forward`
- **Months scored:** December 2019 to September 2020, 10 months. The rule needs last month's price for the same later month, so the first order it can send is in the November 2019 auction. Ten months cannot settle anything; the score is reported for completeness.

## C. California, `crr_follow`
- **What exists.** OASIS returned no awards with owner names, no public bids and no day-ahead node prices for dates before December 2021 (requests for June and October 2021, 2019 and 2015: "No data returned for the specified selection", repeated after the site's queueing message). Auction clearing prices and shadow prices do go back to 2012. The rule copies named awards, so it cannot be run on 2019 to early 2022, nor on 2010-2018.
- **Months scored:** July and August 2022. These are the only unseen months with the six past months the frozen code requires. Rule and settlement unchanged; monthly performance reports exist for both.
- Two months give no t-statistic. This is **not** the older-year test that was asked for; that test cannot be done with public data. The monitor's published yearly results by class of holder (2012-2024) are used instead to judge decay. They describe the market, not this rule.
