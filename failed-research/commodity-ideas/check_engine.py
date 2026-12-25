"""The engine must reward a signal that knows the future, and only through the stated delay."""
import numpy as np
import pandas as pd
from engine import load, run, score
r = load("CORN").ret
for lead, label in [(0, "today's move (already gone)"), (-1, "tomorrow's move (missed by the delay)"), (-2, "the first day held")]:
    s = np.sign(r.shift(lead)).where(r.index.dayofweek == 2, 0)
    x = run(s, {"CORN": 1})["2000":"2014"]
    first = x.gross[x.index.dayofweek == 4]
    print(label, "Friday gross t", round(first.mean() / first.std() * len(first) ** .5, 1))
