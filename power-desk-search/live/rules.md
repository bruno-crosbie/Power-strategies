# GB auction to cash-out: paper trade rules

Fixed on 26 December 2026, before the first order. Reasons and evidence: `../phase2/gb/FINDINGS.md`.

- **What is recorded.** Limit orders for every hour of the next delivery day in the N2EX day-ahead auction. Nothing is sent to an exchange.
- **When.** Between 09:15 and 09:50 UK time, before the auction closes. A file finished after 09:50 is not saved. A day without a file counts as zero.
- **Books, 1 MW an hour each.**
  - `frozen`: the first-phase rule, unchanged. The verdict is on this book.
  - `A`: the same models with volume that rises with the expected gain. A challenger only.
  - `late`: the frozen orders of the same hours one week earlier. A control for slow price trends.
- **Score.** Filled at the published auction price. Settled at the best available Elexon settlement price, restated as later runs arrive. Cost £0.50/MWh.
- **Order files are never edited or remade.** Models refit on the first of each month, as in the back-test. No setting changes.
- **Stop.** A fall of £5,000 per MW from the highest point; 12 months at or below zero; or a rule change that makes a trader's contracts net to zero. Pause after a day worse than -£3,000.
- **Verdict.** 27 December 2028, after 24 months. Pass: t of 2 or more, profit in both years, profit at double cost, and more than `late`.

`orders/` holds the daily files. `ledger.csv` holds daily profit by book. Auction and settlement prices are downloaded each day and are not stored in the repository.
