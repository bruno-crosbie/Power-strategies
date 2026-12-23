// Replays with notes. Prices are from this project's data (N2EX auction, market maker's quotes); causes from the source named.
// at: day and hour the note appears. The replay stops there until "Continue".
window.Demos = [
  { title: "August 2022 price spike", from: "2022-08-15", sel: "W1B", about: "Gas supply fears push week-ahead power far above its last quote, and then far below the next one.", notes: [
    ["2022-08-15 08", "The week of 22 August is quoted near £328. The yellow diamond will show where it really settles."],
    ["2022-08-19 17", "Last quote for that week, near £359. Late this evening Gazprom says Nord Stream will stop for three days from 31 August. It comes too late to move today's prices.", "S&P Global", "https://www.spglobal.com/energy/en/news-research/latest-news/electric-power/082222-european-power-soars-on-gas-supply-fears-german-spot-hits-record-high"],
    ["2022-08-22 11", "The auction for tomorrow clears at £540, after £500 for today. The next week is now quoted near £410."],
    ["2022-08-26 17", "Last quote for the week of 29 August, near £490. Today is the most expensive day in this data, £571."],
    ["2022-08-27 11", "The week of 22 August settles at £508.61, about £150 above its last quote. One MW bought then made about £25,000."],
    ["2022-09-03 11", "The next week settles at £380.81, about £110 below its last quote. One MW bought then lost more than £18,000. The same position was right one week and wrong the next."]] },
  { title: "12 December 2022 cold spell", from: "2022-12-08", sel: "DAB", about: "Freezing, still weather. The day-ahead auction clears far above every forecast here.", notes: [
    ["2022-12-08 08", "Day-ahead base is quoted near £356. Freezing weather and little wind are coming."],
    ["2022-12-11 09", "Last quotes for Monday 12 December, near £390. The auction is held in the next hour."],
    ["2022-12-11 11", "Monday clears at £571, and its peak hours at £809. The hour from 17:00 reaches £1,586. Whoever sold near £390 loses about £4,300 per MW in one day."],
    ["2022-12-12 12", "Two coal units at Drax were told to get ready, then stood down by midday as imports rose. Wind supplies about 3% of demand.", "S&P Global", "https://www.spglobal.com/energy/en/news-research/latest-news/electric-power/121222-uks-last-resort-coal-units-called-and-then-canceled-as-imports-flood-in"],
    ["2022-12-18 11", "Milder and windier: tomorrow clears at £160, less than a third of the price a week before."]] },
  { title: "8 January 2025 tight evening", from: "2025-01-06", sel: "DAP", about: "The grid operator runs short of spare capacity. The auction misses it, then overreacts.", notes: [
    ["2025-01-06 17", "Day-ahead peak for 8 January is quoted near £140."],
    ["2025-01-07 11", "The peak for 8 January clears at £222. At 20:30 this evening the grid operator will warn that it is 1,700 MW short for 16:00 to 19:00.", "NESO", "https://neso.energy/news/what-happened-margins-8-january"],
    ["2025-01-08 12", "A second, automatic warning is sent at 12:01 and withdrawn at 12:32. The wind forecast has fallen by about 2 GW, and about 3 GW of cable imports are unavailable. Balancing the system costs £21 million today.", "NESO", "https://neso.energy/news/what-happened-margins-8-january"],
    ["2025-01-09 11", "The peak for 10 January clears at £334, twice its last quote near £159. The dearest hour is £600. The day after the scare was the expensive one."],
    ["2025-01-10 11", "Tomorrow, a Saturday, clears at £107. Yesterday it was still quoted near £156, because the forecasts had followed the two expensive days up."]] },
  { title: "April 2024 windy weekend", from: "2024-04-02", sel: "W1B", about: "Strong wind takes prices below zero, and the week ahead loses more than a third of its value in four days.", notes: [
    ["2024-04-02 08", "The week of 8 April is quoted near £64."],
    ["2024-04-05 09", "Last quotes for Saturday 6 April, near £36. The week ahead has slipped to about £54."],
    ["2024-04-05 11", "Saturday clears at £6.26, with an average below zero in the peak hours. In 12 hours of the day generators pay to run. High wind causes 53 such hours this month.", "Modo Energy", "https://modoenergy.com/research/en/gb-benchmark-index-battery-energy-storage-april-2024-revenue"],
    ["2024-04-05 17", "The last week-ahead quote is near £39, down from £64 on Tuesday."],
    ["2024-04-13 11", "The week settles at £36.45, close to its last quote. This time the market maker had seen the fall coming."]] },
];
