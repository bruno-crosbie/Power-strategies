"""gas_link: the reference models with gas system inputs. See NOTES.md."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import model as M
import gasf

TABLES = ("new",)
ALL_YEARS = True          # auction model trained on the 2016-20 table as well (gas system inputs are zero there)
AX, BX = ("lp", "dem1"), ()          # gas inputs of the auction model and of the revision model (none there: no gain)
_C = {}


def _gas(H, src, k):
    key = (src, k, len(H), H.index[-1], float(H.da.sum()))
    if key not in _C:
        _C.clear(); _C[key] = gasf.features(H, src, k == "new")
    return _C[key]


def auction(H, k, start, end, B, src):
    if not AX and not ALL_YEARS:
        return B["D"]
    A = _gas(H, src, k)[0]
    J, days = H.copy(), 1500
    if ALL_YEARS and k == "new":
        J = pd.concat([pd.read_parquet(f"{src}/mega/table_old.parquet"), H])
        J.index, days = J.index.as_unit("ns"), 4000
    for c in AX:
        J["g_" + c] = J.dd.map(A[c]).fillna(0.0)
    return M.stage1(J, start, end, extra=["g_" + c for c in AX], days=days, workers=2)


def revise(H, k, qa, start, end, B, src):
    if not BX:
        return M.join(qa, B["e2"].reindex(H.index), 5, B["size"].reindex(H.index))
    X, lev = M.inputs2(H)
    F = _gas(H, src, k)[1]
    for c in BX:
        X["g_" + c] = F[c].fillna(0.0)
    a = max(pd.Timestamp(start) - pd.DateOffset(months=5), H.dd.min() + pd.Timedelta(days=210)) if k == "new" else pd.Timestamp(start)
    E = [M.ridge(H, X, lev, a, pd.Timestamp(end), d) for d in (365, 730, 1500)]
    return M.join(qa, M.mix(H, E, lev), 5, B["size"].reindex(H.index))
