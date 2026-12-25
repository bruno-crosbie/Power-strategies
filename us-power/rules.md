# US power tests: rules fixed before results (25 Dec 2026)
Markets: ERCOT North, PJM Western, NYC, ISO-NE Internal, MISO Indiana, SPP South, CAISO SP15. Hourly prices from EIA copies, to 23 Jun 2025.
Bids for day D use: GFS 06z run of D-1 (complete by about 10:30 UTC, before every deadline), and prices, load and generation to the end of D-2.
Periods: train from 2021; validation Jul 2022 to Dec 2023 (choose variant and threshold); test Jan 2024 to 23 Jun 2025, scored once with the chosen settings. All fits walk forward by quarter.
P&L per MWh of real-time minus day-ahead (or reverse). Cost $1/MWh on one-leg virtual trades and on PJM/ERCOT paths, $2 on two-leg paths elsewhere.
Pass marks for every trade: net t > 2 on daily pooled P&L (Newey-West, 5 lags), positive in a majority of markets, positive without best 5 days.

A. Forecast errors. Stage 1: LightGBM forecasts of load, wind, solar per 4 blocks (0-7, 7-12, 12-17, 17-22 local). Pass: explains >= 5% of the grid operator's load forecast error. The operator forecast's publication time is unknown, so it is NOT an input to the main trade.
   Stage 2 variants: A1 ridge per market, A2 LightGBM pooled, A3 LightGBM sign classifier (net edge = 2p-1), A4 average of A1 and A2. Threshold on |forecast| from {1,2,4} $/MWh (A3: {0.05,0.10,0.20}). Best validation t wins.
B. Congestion. Real-time minus day-ahead price difference between two points. Variants: B1 sign of trailing mean when its t exceeds k (window 60 or 120 days, k 1 or 2); B2 ridge on weather, wind forecast and lags, threshold {1,2,4}. Best validation t wins.
C. Winter stress. When the forecast regional temperature is in the coldest 5% of all earlier days, buy day-ahead and sell real-time (long scarcity), all blocks. One rule, no tuning. Few events expected.
D. Battery. 1 MW / 2 MWh, one cycle a day, 86% round trip, day-ahead prices. Charge and discharge hours chosen from the average day-ahead shape of the previous 7 known days (D-2 back). Perfect foresight shown as the ceiling. Descriptive, no pass mark.
Amendment before any trading result: the stage 1 benchmark is the day-ahead demand forecast each operator files with EIA (EIA-930), because the load forecasts in the EIA price files have errors as small as 1% (SPP), too good to be day-ahead.
