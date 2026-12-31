"""Grade every idea: disproved, not settled, supported or faded. Uses only published t-statistics and period lengths.
Desk strategies use figures after own price impact where it was measured (New York, MISO, California middle case). New York outright has no impact estimate, so it is left as not settled."""
import json, math, os, pathlib
H = pathlib.Path(__file__).resolve().parent; ROOT = H.parents[1]
D = {i["id"]: i for i in json.load(open(ROOT/"docs/failed-research/data/research.json"))["ideas"]}
# years in the search and unseen periods (seasonal ideas count calendar time covered)
Y = {"subsidy-cliff":(3.28,1.98),"one-way-valve":(3.28,1.98),"cold-fleet":(3.28,1.98),"cold-fleet-reversed":(3.28,1.98),"grid-clock":(3.28,1.98),
"once-bitten":(3.28,1.98),"week-ahead-power":(1,1.15),"week-ahead-gas":(1,1.15),"always-sell":(2,1.48),"follow-premium":(2,1.48),"price-regression":(2,1.48),
"us-forecast-errors":(1.5,1.48),"us-load-error":(2.98,1.49),"us-congestion":(1.5,1.48),"us-winter-stress":(0,4.5),"us-spp":(3.48,1.49),"texas-reserves":(.32,.72),
"gas-day-seam":(4,4.3),"neighbour-price":(3.5,4.75),"fear-memory":(4,14.75),"weekend-gas":(15,15),"us-gas-weather":(0,2.27),"switched-off-sunshine":(4,1),
"swiss-early-opinion":(4,1),"gas-hour-breadth":(6,1.33),"tired-reactors":(4,1),"cornered-grid":(4,1),"feedlot-storms":(25,9.25),"petrol-pulls-corn":(9,9.25),
"sugar-or-fuel":(12,9.25),"atlantic-diesel":(25,9.25),"carbon-auctions":(6,7.8)}
# Desk strategies after the second phase. Unseen periods only: (years, t) for each. note = grade set by a fact and not by the t-statistic.
P1 = [("gb-auction","GB auction to cash-out",[(3.73,3.76),(.98,2.34)],None),("ny-spreads","New York zone spreads",[(1.98,1.10)],None),
("ny-outright","New York zones, outright",[(1.98,3.00)],"not settled"),("miso","MISO node spreads, rebuilt",[(6,8.3),(1.96,.10)],"faded"),
("ne-ftr","New England transmission rights",[(6.58,.38),(1.92,2.35)],None),("caiso-crr","California transmission rights",[(1.92,1.80)],None),
("spp-rights","Rights auction rules in SPP and MISO",[(9.6,-5.8),(1.9,-6.2)],None)]
def desk_row(id, name, parts, force):
    T = sum(y for y, _ in parts); S = sum(t*math.sqrt(y) for y, t in parts)/T; t = S*math.sqrt(T); lo, hi = S-1.645/math.sqrt(T), S+1.645/math.sqrt(T)
    g = force or ("supported" if t >= 2 and all(x > 0 for _, x in parts) else "disproved" if hi < 1 else "not settled")
    return dict(id=id, name=name, market="Desk search", years=round(T,1), sharpe=round(S,2), lo=round(lo,2), hi=round(hi,2), unseen_t=round(t,2), grade=g)
def row(id, name, market, y, t):
    ys, yu = y; ts, tu = t; ts = ts or 0; T = ys + yu
    S = (ts*math.sqrt(ys) + tu*math.sqrt(yu))/T; lo, hi = S-1.645/math.sqrt(T), S+1.645/math.sqrt(T)
    g = "supported" if tu >= 2 else "disproved" if hi < 1 else "not settled"
    # years needed for a true Sharpe of 1 to reach t = 2 with 80% power
    return dict(id=id, name=name, market=market, years=round(T,1), sharpe=round(S,2), lo=round(lo,2), hi=round(hi,2), unseen_t=tu, grade=g)
R = [row(k, D[k]["name"], D[k]["market"], y, (D[k]["sel"], D[k]["uns"])) for k, y in Y.items()]
R += [desk_row(*p) for p in P1]
if __name__ == "__main__":
    R.sort(key=lambda r: r["hi"]); json.dump(R, open(H/"results/grades.json", "w"), indent=1)
    from collections import Counter
    for r in R: print(f"{r['name'][:44]:45}{r['market'][:12]:13}{r['years']:5} S {r['sharpe']:6} [{r['lo']:6},{r['hi']:6}] unseen t {r['unseen_t']:6} {r['grade']}")
    print(Counter(r["grade"] for r in R), "years for S=1 to reach t 2 at 80% power:", round((2+.84)**2,1))
