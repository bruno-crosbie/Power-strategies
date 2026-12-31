"""End-of-season storage: a central path and the spread that weather can cause.

The central path starts from the latest weekly storage. EIA's outlook had smaller storage errors than this model in the test, so its
withdrawals are the default centre. This model supplies the effect of weather, of an outage, or of a change in output or exports.
"""
import numpy as np
import pandas as pd

import components as K

MONTH = pd.DateOffset(months=1)


def weather_effect(m, states, wx, origin, months, years, last=None):
    """Extra withdrawal (Bcf/d) in each month under the weather of `n` years earlier, against normal weather. Also returns the fits."""
    last = origin - K.LAG * MONTH if last is None else last
    fits = [(K.by_state_fit(states[c], wx, last, cooling=c == 3045), c == 3045) for c in (3010, 3020, 3045)]
    w_ind, w_res = (states[c].loc[:last].iloc[-24:].mean() for c in (3035, 3010))
    beta = K.freeze_effect(states[9050], wx, last)
    prod = states[9050].loc[:last].iloc[-6:].mean()

    def need(o):
        d = sum(K.by_state_predict(c, wx, months, last, o, cooling=cool).sum(axis=1) for c, cool in fits)
        d = d + K.industrial(m, wx, w_ind, last, months, o)
        frozen = (wx.monthly("freeze", months, o) * prod[list(K.FREEZE_STATES)]).sum(axis=1) * beta
        return d * 1.04 - frozen - K.balancing(m, wx, w_res, last, months, o)          # 4% of demand is used by pipelines
    base = need(origin)
    out = {}
    for n in years:
        try:
            out[(origin.year - n)] = need((origin, n)) - base if n else need(None) - base
        except KeyError:
            continue
    return pd.DataFrame(out)


def project(start_level, centre, effect):
    """Month-end storage for the central path and each weather year. `centre` and `effect` are Bcf/d withdrawals."""
    days = pd.Series(centre.index.days_in_month, centre.index)
    mid = start_level - (centre * days).cumsum()
    return mid, pd.DataFrame({y: mid - (effect[y] * days).cumsum() for y in effect})


def passed_on(shock, cfg):
    """Cumulative change in storage from a daily change in withdrawals, after the market has responded.

    In past winters 71% of the modelled weather effect was still visible at the end of March and none of it by the next October.
    In summer half of it was visible at the end of October. `cfg` holds these shares.
    """
    winter = shock.index.month.isin([11, 12, 1, 2, 3])
    total = (shock * np.where(winter, 0, cfg["summer_share"])).cumsum()
    for _, w in shock[winter].groupby(shock.index[winter].year + (shock.index[winter].month > 10)):
        end = pd.Timestamp(w.index[-1].year, 3, 31)
        fade = np.clip(1 - (shock.index - end).days.values / 214, 0, 1)                 # 214 days from 31 March to 31 October
        total += w.reindex(shock.index).fillna(0).cumsum() * cfg["winter_share"] * np.where(shock.index > end, fade, 1)
    return total
