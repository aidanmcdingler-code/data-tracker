"""The daily run: download every source, save the raw files, build the history,
write the status file, and open or update the GitHub Issue for the day.

Run:  python -m tracker.run
"""

import gzip
import json
import os
import shutil
import time
import traceback
from datetime import datetime, timezone

from . import build
from .issues import update_daily_issue
from .sources import active_sources, convert, fetch


def fetch_with_retry(source, tries=3, wait=20):
    """Download a source, trying again after a short wait if it fails (for example a rate limit)."""
    for attempt in range(1, tries + 1):
        try:
            return fetch(source)
        except Exception:  # noqa: BLE001
            if attempt == tries:
                raise
            time.sleep(wait * attempt)


def fetch_all(date):
    """Call every source. One failure does not stop the others.

    A source that fails writes no raw file. The result of every source is recorded.
    """
    day_dir = os.path.join(build.RAW, date)
    # A second run on the same day replaces that day's raw files.
    if os.path.isdir(day_dir):
        shutil.rmtree(day_dir)
    os.makedirs(day_dir, exist_ok=True)
    results = []
    for source in active_sources():
        try:
            raw = fetch_with_retry(source)
            count = len(convert(source["name"], raw, date))  # check the response before saving it
            if count == 0:
                raise ValueError("the source returned no tracked items")
            path = os.path.join(day_dir, f"{source['name']}.{source['format']}.gz")
            with gzip.GzipFile(path, "wb", mtime=0) as f:
                f.write(raw)
            results.append({"name": source["name"], "ok": True, "count": count})
            print(f"ok   {source['name']}: {count} items")
        except Exception as exc:  # noqa: BLE001 - any failure is recorded and the run goes on
            results.append({"name": source["name"], "ok": False, "count": 0, "error": str(exc)[:300]})
            print(f"FAIL {source['name']}: {exc}")
            traceback.print_exc()
    if not os.listdir(day_dir):
        os.rmdir(day_dir)
    return results


def main():
    now = datetime.now(timezone.utc)
    date = now.strftime("%Y-%m-%d")
    run_time = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    results = fetch_all(date)

    os.makedirs(build.RUNS, exist_ok=True)
    with open(os.path.join(build.RUNS, f"{date}.json"), "w", newline="", encoding="utf-8") as f:
        json.dump({"run_time": run_time, "date": date, "sources": results}, f, indent=2)
        f.write("\n")

    rows, status = build.main()
    print(f"run {date}: {sum(r['ok'] for r in results)}/{len(results)} sources ok")

    if os.environ.get("GITHUB_ACTIONS") == "true":
        try:
            update_daily_issue(date, rows)
        except Exception as exc:  # noqa: BLE001 - the issue step must not block the commit
            print(f"issue step failed: {exc}")
            traceback.print_exc()


if __name__ == "__main__":
    main()
