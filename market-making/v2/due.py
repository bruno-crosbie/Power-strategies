"""Prints due=true when an hour of quotes may be missing. Runs before anything is installed."""
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

now = dt.datetime.now(ZoneInfo("Europe/London")).replace(tzinfo=None) - dt.timedelta(minutes=10)
last = dt.datetime.fromisoformat(json.loads((Path(__file__).resolve().parents[2] / "docs/terminal/data/live.json").read_text())["last"])
if now.hour < 7: now -= dt.timedelta(days=1); now = now.replace(hour=17)
now = now.replace(hour=min(now.hour, 17), minute=0, second=0, microsecond=0)
print(f"due={'true' if now > last else 'false'}")
