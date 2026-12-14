# REMIT swarm round 2 — addendum to /home/user/remit/variants/BRIEF.md (read that first; all its rules still apply)
Round 1 result: rules/ML on outage events found no robust edge. B and D overfit to errors of the shared baseline (features like p_same_sp7 - baseline); the 2024 relationship flipped.
Avoid that trap: features must describe the OUTAGE and system tightness, not "is the baseline too high/low".
Variant summaries and code from round 1 are in /home/user/remit/variants/{A,B,C,D,E}/ (E survived 2024 then lost on test after slippage).

Scorer extensions (harness/evaluate.py, do not modify):
- trades may carry `signal_time` (UTC) to trade on a later REMIT revision instead of the first message; optional `end_time`.
  When signal_time is given, mrid can be any REMIT mrid (it is not joined to events.parquet).
- size_mw < 0 is a SHORT (earns baseline - price).
- score(..., price="ssp") values held half-hours at the system (imbalance) price instead of MID; event_targets(..., price="ssp") likewise.
- Period "test" (2025-01..2026-11) has ALREADY been used. Do not score it. Rank on "val" (2024), scored once. Survivors will be judged on live paper trading.

Report back as in BRIEF.md, plus: how many trades per year to expect live.
