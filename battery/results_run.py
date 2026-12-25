"""Runs every policy, location and battery length over the whole period and stores daily results in data/runs.pkl."""
import pickle
import sys
from dataclasses import replace

from joblib import Parallel, delayed

from backtest import POLICIES, Battery, Policy, run
from fetch import DATA
from sites import REGION

REGIONS = list(dict.fromkeys(REGION.values()))


def jobs():
    j = {("policy", k): (Battery(), p) for k, p in POLICIES.items()}
    for r in REGIONS:
        j["region", r] = (Battery(), Policy(region=r))
        j["region, no reserve", r] = (Battery(), Policy(region=r, reserve=False))
    for e in (1.0, 4.0):
        j["duration", e] = (Battery(E=e), Policy())
        j["duration, no reserve", e] = (Battery(E=e), Policy(reserve=False))
        j["duration, perfect", e] = (Battery(E=e), POLICIES["perfect"])
    return j


if __name__ == "__main__":
    j = jobs()
    r = Parallel(4, verbose=5)(delayed(run)(*a) for a in j.values())
    pickle.dump(dict(zip(j, r)), open(DATA / "runs.pkl", "wb"))
