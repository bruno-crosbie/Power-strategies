# Rules written before any result was seen (25 Dec 2026)
Data: EIA copies of ISO hourly prices, 17 Oct 2020 to 23 Jun 2025. Hubs: ERCOT North, PJM Western, NYC zone, ISO-NE Internal, MISO Indiana.
DART = day-ahead minus real-time price, averaged over four local-time blocks: night 0-7, morning 7-12, afternoon 12-17, evening 17-22 (hours beginning; 22-24 dropped).
Trade is 1 MW per hour of a block. Bids for day D use prices to end of D-2 only.
R1: always sell day-ahead, buy real-time. R2: side = sign of trailing 60-day mean DART for that hub and block.
R3: ridge per hub on block DART, inputs = lagged DART (D-2, D-3, 7-day and 28-day means), lagged real-time level, block, weekday, month; refit monthly on all earlier data, target clipped at 1st/99th percentile of training; trade if |forecast| > cost.
Cost: $1/MWh assumed (fees plus uplift), also shown at 0 and 2.
Development 2020-10 to 2023-12. Test 2024-01 to 2025-06, run once.
Pass: net t > 2 pooled over hubs, positive in at least 4 of 5 hubs, positive without best 5 days.
