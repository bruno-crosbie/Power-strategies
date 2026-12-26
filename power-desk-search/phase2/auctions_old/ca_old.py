"""crr_follow, frozen, on July and August 2022 (the only unseen months with enough public files; see PLAN.md)"""
import os, sys
R = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(R, "..", "..", "caiso_crr"), os.path.join(R, "..", "..", "common")]
import strategy as S
x = S.run("/home/user/desk/phase2/auctions_old/caiso/data", "2022-07-01", "2022-08-31")["crr_follow"]
x["net"] = x.gross - x.cost; print(x.round(0).to_string()); x.round(2).to_csv(f"{R}/results/ca_older_monthly.csv", index_label="month")
