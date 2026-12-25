# Failed research

Trading ideas for power, gas and commodities that did not become strategies: the rules, the test code and the stored results.
Page: https://bruno-crosbie.github.io/Power-strategies/failed-research/

36 ideas were tested. 34 failed and two are not settled: Texas reserves, a near miss, and petrol to corn, which passed on unseen data
after losing in training. A further 34 versions were cut inside the main strategies.

## Folders
| Folder | Contents | Rules committed before scoring |
|---|---|---|
| [`gb-power-ideas/`](gb-power-ideas/) | Five GB power ideas and one reversed follow-up | Branch `five-gb-ideas`, scored at `c84912c` |
| [`us-ideas/`](us-ideas/) | Five US power and gas ideas | Branch `us-five-ideas`, scored at `860269c` |
| [`europe-ideas/`](europe-ideas/) | Five European power and gas ideas | Branch `europe-five-ideas`, scored at `84420e5` |
| [`commodity-ideas/`](commodity-ideas/) | Cattle, corn, sugar, diesel and carbon ideas | Branch `five-commodity-ideas`, versions frozen at `33ec850` |
| [`gb-gas-and-solar/`](gb-gas-and-solar/) | Wind surprise to gas price; missing solar panels | |
| [`us-gas-weather-rule/`](us-gas-weather-rule/) | Rules of the US gas weather trade | |
| [`inputs/`](inputs/) | Summary results of tests whose code or prices are not stored here | |

Two earlier tests have their own folders: [`solar-check/`](../solar-check/) and [`french-nuclear/`](../french-nuclear/). Versions cut from
the main strategies are in [`remit/`](../remit/), [`imbalance/`](../imbalance/) and [`weather-fade/`](../weather-fade/).

## Rebuilding the page
`python3 failed-research/build.py` reads the stored results and writes `docs/failed-research/data/research.json`. No packages are needed.

## Limitations
- Raw market prices are not stored, because reuse rights are unclear for several sources. Each study's rules name its sources.
- California carbon auctions, the fifth commodity idea, has not been scored and is not counted.
- Unseen commodity results are quoted from the study summary in `inputs/commodity-unseen.json`.
- Several scripts read downloaded prices from a local path set at the top of the file. The path has to be changed before a rerun.
- Every unseen period listed has now been used. A repeat test needs new prices.
