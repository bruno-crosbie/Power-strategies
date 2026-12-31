"""Is there a half-hour to decide right now? The workflow asks this first, so a run with nothing to do ends in seconds.

A half-hour is decided 90 to 60 minutes before it starts, so exactly one is open at any moment.
Prints due=true or due=false for GitHub Actions. Standard library only: it runs before anything is installed.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
BOOKS = [RESULTS / f"live_trades{x}.csv" for x in ("", "_solar", "_weather")]   # any model still to decide makes a run due


def open_period(now: datetime) -> datetime:
    """Start of the half-hour whose decision window contains `now`."""
    return now.replace(minute=now.minute // 30 * 30, second=0, microsecond=0) + timedelta(minutes=90)


def is_due(now: datetime, books: list[Path] = BOOKS) -> bool:
    return any(not decided(now, b) for b in books)


def decided(now: datetime, book: Path) -> bool:
    if not book.exists():
        return False
    with book.open(newline="") as f:
        return open_period(now) in {datetime.fromisoformat(r["start"]) for r in csv.DictReader(f)}


if __name__ == "__main__":
    print(f"due={str(is_due(datetime.now(timezone.utc))).lower()}")
