# Power desk search

Trading rules for GB, New York, New England, California, MISO and SPP power. Page: `docs/power-desk/`.

**Result.** The GB auction to cash-out rule is the best candidate: two separate unseen periods in profit (2017-21 t 3.8, 2026 t 2.3), useful size about 10 MW.
New England, California and New York are not settled. MISO was real from 2012 to 2024 and has faded. The rights auction rules lose money in SPP and MISO.
No strategy meets the first-phase mark of t 3.2.

**First phase.** Each rule was designed on older data and scored once on locked prices from 2025 or 2026.
**Second phase.** Rules were run unchanged on years before their design period, then studied for cause, own price impact, size and bad days.

**Corrections.** New York was first reported as a pass at t 3.53. NYISO's archive lacks 19 days of July 2026, which had been counted as zero; with them filled t is 3.12.
Some New England price files for 2019-20 list nodes twice and were double counted; the search result barely changed. `AUDIT.md` and `newyork/NOTES.md` were written before these corrections.

| Path | Contents |
|---|---|
| `phase2/RULES.md` | Grades, older-year tests and marks for the second phase |
| `phase2/gb/`, `auctions_old/`, `newyork/`, `miso/`, `auctions_new/` | `FINDINGS.md` (full account), `PLAN.md` (fixed before scoring), code, `trials.csv`, `results/` |
| `phase2/grade.py`, `phase2/book.py` | Evidence grades and the combined book after own price impact |
| `live/` | Daily GB paper trade: `rules.md`, `live.py`, recorded orders |
| `RULES.md`, `BRIEF.md`, `common/desk.py` | First-phase rules, analyst brief, guarded downloads and scorer |
| `newyork/`, `gb/`, `newengland/`, `miso/`, `caiso_crr/` | First-phase `strategy.py` (frozen), `NOTES.md`, `trials.csv` |
| `nextday/`, `transfer/`, `AUDIT.md` | Broker price study, New York rule in other markets, first audit |
| `results/` | Profit series. No market prices are stored |
| `build.py` | Writes the page data |
