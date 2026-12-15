"""Collect every swarm leaderboard into docs/lab/data/overview.json for the Trading Lab overview tab.
Run:  python lab/export_overview.py [weather leaderboard.json ...]
(default: weather-fade/day-ahead/results/leaderboard.json and leaderboard3.json; round-3 finalists count as kept)"""
import json, os, sys
R = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(R, "docs", "lab", "data", "overview.json")
rows = []

imb_v = json.load(open(f"{R}/imbalance/results/leaderboard_valid.json"))
imb_t = {r["name"]: r for r in json.load(open(f"{R}/imbalance/results/leaderboard_test.json"))}
dec = json.load(open(f"{R}/imbalance/results/swarm_decisions.json"))
for r in imb_v:
    kept = r["name"] in dec.get("kept", {})
    t = imb_t.get(r["name"]) if kept or r["name"] in ("lgbm_recent",) else None
    rows.append({"strategy": "imbalance", "name": r["name"], "idea": r["idea"], "status": "kept" if kept else "cut",
                 "why": dec.get("kept", {}).get(r["name"]) or dec.get("cut", {}).get(r["name"], ""),
                 "rank_pnl": r["pnl_gbp"], "rank_pnl_stress": r["pnl_stress_gbp"], "rank_sharpe": r["sharpe"], "trades": r["trades"],
                 "test_pnl": t["pnl_gbp"] if t else None})

rb = json.load(open(f"{R}/remit/results/backtest.json"))
for r in rb["board"]:
    rows.append({"strategy": "remit", "name": f"{r['id']}. {r['name']}", "idea": r["idea"], "status": r["status"].lower(), "why": r["why"],
                 "rank_pnl": r["pnl"], "rank_pnl_stress": r["pnl_s3"], "rank_sharpe": r["sharpe"], "trades": r["trades"],
                 "test_pnl": rb["summary"].get(r["id"], {}).get("test", {}).get("0", {}).get("pnl_gbp")})

WDIR = f"{R}/weather-fade/day-ahead/results"
wpaths = sys.argv[1:] or [f"{WDIR}/leaderboard.json", f"{WDIR}/leaderboard3.json"]
wrule = ""
for wpath in wpaths:
    if not os.path.exists(wpath):
        continue
    w = json.load(open(wpath))
    wrule = w["rule"]
    rnd = "round 3" if "3" in os.path.basename(wpath) else "rounds 1-2"
    for r in w["variants"]:
        v = r["validation"]
        rows.append({"strategy": "weather", "name": r["name"], "idea": f"[{rnd}] " + r["thesis"],
                     "status": "kept" if r["status"] in ("finalist", "kept") else "cut", "why": r.get("reason", ""),
                     "rank_pnl": v["pnl_gbp"], "rank_pnl_stress": r.get("validation_cost5", {}).get("pnl_gbp"), "rank_sharpe": v["sharpe"],
                     "trades": v["trades"], "train_pnl": r["train"]["pnl_gbp"], "test_pnl": r.get("holdout", {}).get("pnl_gbp")})
json.dump({"rows": rows, "rules": {
    "imbalance": dec["rule"],
    "remit": "Trained 2021-23, ranked once on 2024; a variant had to make money in 2024 to survive. Test Jan 2025 - Nov 2026, then live paper from Dec 2026.",
    "weather": wrule}}, open(OUT, "w"), indent=0)
print(len(rows), "rows ->", OUT)
