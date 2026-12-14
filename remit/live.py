"""One REMIT paper-trading run: pull recent Elexon data, rebuild features, score the surviving
variants (E and I) on everything published since 1 Dec 2026, and rebuild docs/remit.html.
Trades are rebuilt only from data published before each decision, so a batch run gives the same
trades as running in real time. Safe to re-run."""
import datetime as dt, os, subprocess, sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent
os.environ.setdefault("REMIT_HOME", str(ROOT))
os.environ.setdefault("REMIT_DATA", str(ROOT / "data"))
DATA = Path(os.environ["REMIT_DATA"])
for sub in ("remit_raw", "prices", "forecasts"):
    (DATA / sub).mkdir(parents=True, exist_ok=True)
today = dt.date.today()
def run(*args):
    print("+", " ".join(args), flush=True)
    subprocess.run([sys.executable, *args], check=True, cwd=ROOT)
fresh = not (DATA / "prices" / "mid_apx.parquet").exists()
run("src/pull_remit.py", str((today - dt.timedelta(days=120)).year), str(today.year))
run("src/pull_prices.py", str(today - dt.timedelta(days=150 if fresh else 10)))
run("src/pull_forecasts.py", str((today - dt.timedelta(days=150 if fresh else 35)).replace(day=1)))
run("src/build_base.py")
run("harness/baseline.py")
for v in ("E", "I"):
    run("live_variant.py", v)
(ROOT / "results" / "live_state.json").write_text(json.dumps({"last_run_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")}))
run("report.py")
