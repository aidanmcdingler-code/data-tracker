"""Build data/history.csv and data/status.json from the raw files alone.

Run:  python -m tracker.build

The history depends only on data/raw/<date>/<source>.<format>.gz. Running this again
produces the same file, and a change to a rule applies to every day of the history.
"""

import csv
import gzip
import json
import os
from datetime import datetime, timezone

from .moves import compare_days
from .sources import COLUMNS, convert, source_by_name

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")
RUNS = os.path.join(DATA, "runs")
HISTORY = os.path.join(DATA, "history.csv")
STATUS = os.path.join(DATA, "status.json")


def raw_files(raw_dir=RAW):
    """[(date, source_name, path)] for every raw file, oldest date first."""
    out = []
    if not os.path.isdir(raw_dir):
        return out
    for date in sorted(os.listdir(raw_dir)):
        day = os.path.join(raw_dir, date)
        if not os.path.isdir(day):
            continue
        for fname in sorted(os.listdir(day)):
            if fname.endswith(".gz"):
                name = fname.split(".")[0]
                out.append((date, name, os.path.join(day, fname)))
    return out


def raw_dates(raw_dir=RAW):
    """Different dates that have at least one raw file."""
    return sorted({d for d, _, _ in raw_files(raw_dir)})


def build_history(raw_dir=RAW):
    """Convert each day's raw files to one row per item and stack them, sorted by date then item_id.

    A day with no raw file for a source has no rows from that source.
    """
    rows = []
    for date, name, path in raw_files(raw_dir):
        source_by_name(name)  # every raw file must belong to a known source
        with gzip.open(path, "rb") as f:
            rows.extend(convert(name, f.read(), date))
    rows.sort(key=lambda r: (r["date"], r["item_id"]))
    return rows


def write_history(rows, path=HISTORY):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLUMNS})


def read_history(path=HISTORY):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_status(rows, run_time, run_date, run_sources, dates):
    """Describe the latest run. Counts use the run's own date, so they are 0 if it got no raw files."""
    cmp = compare_days(rows, run_date)
    return {
        "run_time": run_time,
        "first_run_date": dates[0] if dates else "",
        "days_with_success": len(dates),
        "items": len(cmp["today_ids"]),
        "new_today": len(cmp["appeared"]),
        "gone_today": len(cmp["disappeared"]),
        "sources": run_sources,
    }


def latest_run(runs_dir=RUNS):
    """The record the latest run wrote to data/runs/<date>.json."""
    if not os.path.isdir(runs_dir):
        return None
    files = sorted(f for f in os.listdir(runs_dir) if f.endswith(".json"))
    if not files:
        return None
    with open(os.path.join(runs_dir, files[-1]), encoding="utf-8") as f:
        return json.load(f)


def main():
    rows = build_history()
    write_history(rows)
    dates = raw_dates()
    run = latest_run()
    if run:
        status = build_status(rows, run["run_time"], run["date"], run["sources"], dates)
    else:
        now = datetime.now(timezone.utc)
        status = build_status(rows, now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                              dates[-1] if dates else now.strftime("%Y-%m-%d"), [], dates)
    with open(STATUS, "w", newline="", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
        f.write("\n")
    print(f"history: {len(rows)} rows over {len(dates)} days; latest run: {status['items']} items, "
          f"{status['new_today']} new, {status['gone_today']} gone")
    return rows, status


if __name__ == "__main__":
    main()
