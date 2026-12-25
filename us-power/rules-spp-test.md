# SPP confirmation test. Rules fixed before SPP prices after 23 June 2025 were downloaded (25 December 2026)

Note added 25 December 2026: the figures below are from a first scoring with a fault, see the correction in `README.md`. They are kept as written.

The third test missed its pass marks overall (t 1.8, two of four markets in profit) but California did well on its own (t 3.9). In the search on seen prices the two strongest markets were CAISO (t 4.8) and SPP (t 4.4). SPP was not testable then because its site was blocked.

- Strategy: the third-test rule, unchanged. The models are refitted with the same settings and dates. SPP prices after 23 June 2025 are never used for fitting, only as inputs.
- Market: SPP North and South hubs, 24 June 2025 to 19 December 2026, or the last day published.
- Cost: $0.50/MWh.
- Pass marks: t above 2 (Newey-West, 5 lags) and profit without the best five days.
