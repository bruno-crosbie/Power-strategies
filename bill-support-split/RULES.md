# UK supports energy bills, a harder-right EU does not: rules fixed before testing

Written 26 December 2026, before any profit was calculated from these event lists.

**What was already known.** The September 2022 gilt fall and the October 2022 recovery are common knowledge, and both sit inside the sample. Large daily bond moves were listed while checking the price files. The gas spread table for 2022 was also seen. Some late 2026 levels were read in the news (10-year gilt near 5.05%, French spread near 155 basis points). So this is not a blind test, and every result is also shown without September to October 2022.

## Claim
The scenario has two halves, and a trade on it should earn on both:
- **A. Support gap.** The UK adds bill support (or an EU country removes it). The UK borrows more, and UK households keep more spending money.
- **B. Hard-right gain.** A hard-right party gains in an EU country. The risk premium rises on euro area shares and money moves into German bonds.

## Signs
- A: +1 when the UK adds support or a large EU country removes it. -1 for the reverse.
- B: +1 when the hard right gains power or beats expectations. -1 when it falls short.

Included in A: household electricity, gas or heating support by the UK, Germany, France, Italy or Spain, worth about GBP 0.8bn or more. Excluded as ambiguous: 17 November 2022 (UK guarantee extended but made less generous).
Included in B: national and European Parliament elections in Germany, France, Italy, Spain, the Netherlands and Austria since 2017, and the two eastern German state elections of September 2026. Excluded as ambiguous: Spain April 2019 and the European election of May 2019.

## Legs (direction for a +1 event)
1. **Rates:** sell the 10-year gilt, buy the 10-year bund.
2. **Shares:** buy the FTSE 250 (UK domestic), sell the Euro Stoxx 50, currency hedged.
3. **Sterling:** sell sterling against the euro. A only: the two halves point in opposite directions, so B is reported but not scored.
4. **Gas:** buy NBP, sell TTF. A only.
5. **Suppliers:** buy Centrica, sell E.ON. A only.

**Main trade:** legs 1 and 2 in equal risk, on A and B events together. Legs alone are secondary.

## Trade
- Event date: first trading day on which markets could react. Entry at the close of the next trading day, so the first jump is never counted.
- Exit 20 trading days later. 5, 10, 40 and 60 days are sensitivity only.
- Each leg is scaled to 10% yearly volatility from the 60 days before entry, at most 5 times capital.
- A new event in the same family is ignored while a trade is open.
- Costs for the round trip, before scaling: rates 0.04%, shares 0.15%, sterling 0.03%, gas 1.2%, suppliers 0.4%.
- Gas: front month. Returns from two trading days before month end to the first trading day of the month are set to zero, because the contracts change then.

## Periods
Development to end 2023. Unseen 2024 to 2026.

## Control
5,000 sets of random dates, matched by year and carrying the same signs. The p-value is the share of random sets with a mean at least as good.

## Pass marks for the main trade
1. Mean net profit above zero in development and in unseen data.
2. p-value below 0.10.
3. Above zero without its best trade.
4. Above zero without September to October 2022.
5. Above zero on A alone and on B alone.

Six things are scored (the main trade and five legs), so one p-value below 0.10 among them is roughly what chance gives. Below 0.02 would be strong.
