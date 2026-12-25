# Five-day weather rule for US gas futures (written before the final test)

Written 24 December 2026, before any futures result from January 2022 onward was computed.

- Signal: change in the six-day population-weighted heating-degree forecast (15 cities, GFS 00:00 UTC run, days 1 to 6 ahead) since the previous trading day.
- Size: signal divided by 3.76 (its standard deviation, December 2009 to 2018), limited to between -2 and +2.
- Trade: buy after a colder change and sell after a milder one, at that day's futures settlement. Hold five trading days in the nearest contract, rolling the day after expiry. Each day's trade is one fifth of the full size, so positions overlap.
- Season: signals from November to March only.
- Cost: 0.1% of the amount traded.
- Sample: January 2022 to 5 April 2024, run once.
- Pass, all three needed: positive after costs; still positive without the five best days; t value above 1.65.
- A fail closes the idea. No second version will be tried on this sample.
