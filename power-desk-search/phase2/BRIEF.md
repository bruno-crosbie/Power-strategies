# Second-phase brief
Read `RULES.md` here, `../RULES.md`, `../BRIEF.md` (timing, realism, machine limits still apply), the NOTES.md of your desk, and `../AUDIT.md` if your desk is in it.
The aim is depth: a research file that a head of trading could question for an hour. The first phase took hours; assume nothing in it was checked twice.

## Conduct
- Older-year tests: freeze first. Before computing any profit on older years, write `PLAN.md` in your folder: years, every forced change, costs used, and the score to be reported. Then score once. Report the result whatever it is. If a coding fault is found afterwards, report both scores and say why.
- Never print or compute profit on older years "to see if it runs". Test the code on search years; check older files by row counts and price ranges only.
- Count and log every new comparison in `trials.csv` in your folder.
- Downloads through `desk.get` (`../common/desk.py`). Its lock on 2025-26 stays in force unless your task says otherwise. Do not set DESK_UNLOCK unless told. Never put a person's name or email in a request.
- State what is measured, what is assumed and what is not known. Do not write a strong result into a weak one or the reverse.
- Do not edit first-phase files, `docs/`, or another desk's folder. No git. No agents of your own. No raw prices in the repository: summaries and profit series only.
- Machine: 4 cores and 15 GB shared by five analysts. At most 2 threads and 2.5 GB each. Vectorise. Test on a small slice first. Scratch in `/home/user/desk/phase2/<desk>/`, under 8 GB. Reuse data already in `/home/user/desk/<desk>/` (read only).
- Stop your own background processes when you finish.
- **Save as you go.** You may be cut off without warning. After each finished piece of work, append it to `FINDINGS.md` and write its data file.

## Hand in, in `/home/user/power-strategies/power-desk-search/phase2/<desk>/`
- `PLAN.md` (where there is an older-year test), the code, `trials.csv`.
- `FINDINGS.md`: impersonal, plain engineering English, British spelling, short sentences, numbers with units, a source link for each outside fact. Sections: Summary (8 lines at most), Why it pays and who loses, Older-year or new-market test, Where the profit comes from, What each input is worth, Costs and price impact, Size, Bad days, What would stop it (with a numeric stop rule), Open questions, Next test.
- `results/*.csv` or `.json`, small, for charts: one row per bar or point, clear column names. At least: profit by year, by season or month, by hour or product, by place; ablation (input removed, t, net per MWh); size against profit; daily or monthly profit series of anything scored.
Final message to the lead, 20 lines at most: results with numbers, what changed your view, the weakest point.

## Second sitting (26 December 2026)
All five analysts were cut off by a usage limit after one hour. You take over a desk part-way. Files saved in the desk folder and in scratch are the previous analyst's work: check what you rely on, then carry on. Do not redo finished work.
Work economically: aim to be finished in about 60 to 75 minutes. Print short outputs. Do not read whole large files. Write each section of `FINDINGS.md` as soon as its numbers exist, and finish with a complete file even if some items are listed as not done.
Commands longer than nine minutes must run in the background with output to a log.
