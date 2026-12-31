"""The outward greedy choice equals the linear programme, and extra network capacity never raises the cost."""
import numpy as np
from scipy.optimize import linprog

from model import dispatch, dispatch_many


def test_greedy_is_optimal():
    r = np.random.default_rng(0)
    for _ in range(300):
        u, k = 14, 5
        zone, avail, price = r.integers(0, k, u), r.uniform(0, 300, u), r.uniform(-120, 80, u)
        cap = np.cumsum([avail[zone == i].sum() for i in range(k)])
        need = np.minimum(r.uniform(0, 1500, k) * (r.random(k) > .3), cap)
        x, short = dispatch(need, avail, price + 200, zone)          # +200: every MW also needs replacing, so no unit is switched off for profit
        lp = linprog(price + 200, A_ub=-np.array([(zone <= i).astype(float) for i in range(k)]), b_ub=-need, bounds=list(zip(np.zeros(u), avail)))
        assert short < 1e-6 and abs((price + 200) @ x - lp.fun) < 1e-4, ((price + 200) @ x, lp.fun)
        y, s = dispatch_many(need[None], avail[None], price[None], zone)
        assert np.allclose(y[0], x)


def test_more_capacity_never_costs_more():
    r = np.random.default_rng(1)
    for _ in range(100):
        zone, avail, price, need = r.integers(0, 4, 10), r.uniform(0, 300, 10), r.uniform(80, 280, 10), r.uniform(0, 900, 4)
        need = np.minimum(need, np.cumsum([avail[zone == i].sum() for i in range(4)]))
        a, b = dispatch(need, avail, price, zone)[0] @ price, dispatch(need * [1, .8, 1, .9], avail, price, zone)[0] @ price
        assert b <= a + 1e-6


if __name__ == "__main__":
    test_greedy_is_optimal()
    test_more_capacity_never_costs_more()
    print("ok")
