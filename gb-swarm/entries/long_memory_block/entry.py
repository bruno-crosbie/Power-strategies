"""long_memory with a revision that can be traded as it is assumed: one volume for each four-hour block (23-03, 03-07, ... UK), fixed 8.5 h before the block starts.

Written by the lead after the 2025-26 scores, because single hours may not fill at the market index. Nothing in it was tuned: the forecast is the one
long_memory makes for the first hour of the block, and the position rule is the reference rule applied to the block's mean auction position."""
import importlib.util, os, sys
import pandas as pd
import model as M
_s = importlib.util.spec_from_file_location("long_memory_entry", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "long_memory", "entry.py"))
L = importlib.util.module_from_spec(_s); sys.modules["long_memory_entry"] = L; _s.loader.exec_module(L)
TABLES, auction = L.TABLES, L.auction


def revise(H, k, qa, start, end, B, src):
    e = L.expected(H, k, start, end, B, src)
    key = [H.dd, ((H.hr + 1) % 24) // 4]
    first = ((H.hr + 1) % 4 == 0)                                            # clock-change blocks start at the same clock hour
    f = lambda x: x.where(first).groupby(key).transform("first")
    size, mean = B["size"].reindex(H.index), qa.groupby(key).transform("mean")
    return (qa + M.join(mean, f(e), 5, f(size).fillna(1.0)) - mean).clip(-1, 1)
