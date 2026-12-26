# Political responses to price shocks: rules fixed before testing

Written 26 December 2026, before any profit was calculated from the event list.

**What was already known.** The 2022 gas peak (late August) and its order relative to the policy dates is common knowledge, so 2021 to 2022 cannot count as evidence. While collecting the 2026 events, news pages also quoted a few 2026 prices (TTF near EUR 88 on 19 October and 68 on 16 December; Brent near 118 on 29 April and 90 on 17 April). The rules were not adjusted to these, but 2026 is a weaker test than a fully blind one.

## Claim
Governments move late, when the price is already painful. So:
1. **Supply cut:** when a government or state company cuts supply, buy gas.
2. **Rescue (gas):** when governments then step in on price, sell gas.
3. **Rescue (oil):** when strategic stocks are released, sell crude.
4. **Net zero:** when a clean energy subsidy is granted, sell clean energy shares against the S&P 500; when one is removed, buy them. The news is assumed to be overdone.
5. **Windfall:** when a government taxes generators, sell their shares against the national index.

## Trade
- Entry: close of the first trading day after the event date. The jump on the day itself is never counted.
- Exit: 20 trading days later. 5, 10, 40 and 60 days are reported as sensitivity only.
- Rule 2 needs a price shock: the gas price at entry at least 1.5 times its average over the previous 250 trading days.
- A new event on the same rule is ignored while a trade is open.
- Size: each trade scaled to 10% yearly volatility from the 60 days before entry, at most 2 times capital. Both plain and scaled results are reported; plain is the headline.
- Gas: Dutch TTF front month. The return on contract-roll days is removed. NBP front month is a check, not a second trade.
- Oil: Brent spot (EIA) before June 2010; the BNO Brent fund after, because it includes the cost of rolling.
- Clean energy: average of TAN and ICLN, less SPY.
- Windfall, UK: average of Centrica, SSE, Greencoat UK Wind and TRIG, less FTSE All-Share. EU: average of RWE, E.ON and Orsted, less Euro Stoxx 50.
- Round-trip costs: gas 0.6%, oil 0.2%, clean energy 0.3%, windfall 0.4%.

## Periods
- Stock release, gas intervention, windfall: development to end 2025, unseen 2026.
- Net zero: development to end 2022, unseen 2023 to 2026.
- Supply cut: development to end 2022, unseen 2023 to 2026.

## The control that matters
A price that has spiked often falls anyway. Each rule is compared with 5,000 sets of random dates drawn from days with the same state: same calendar year and price ratio to its 250-day average within 0.25 (net zero and windfall: same year only). The placebo p-value is the share of random sets with a mean at least as good.

## Pass marks
1. Mean net profit above zero in development and in unseen data.
2. Placebo p-value below 0.10 on all trades.
3. Still profitable without the best trade.
A rule passing all three is "worth paper trading", not proven: every rule has few events. All five rules are reported whatever the result.

## Also described, not traded
The political reaction function: how often an intervention follows within 20 trading days, by price ratio.
