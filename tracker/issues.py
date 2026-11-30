"""Open (or update) the GitHub Issue for the day and close the previous day's issue.

Uses the gh command-line tool that GitHub Actions provides, with GH_TOKEN set.
"""

import json
import os
import subprocess
import tempfile

from .moves import TOP_N, compare_days

LABEL = "daily-report"


def _gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def _usd(x):
    if x >= 100:
        return f"${x:,.2f}"
    if x >= 1:
        return f"${x:,.4f}"
    return f"${x:,.6f}"


def issue_body(date, rows):
    c = compare_days(rows, date)
    lines = [f"Data Tracker report for {date} (UTC).", ""]
    if c["previous_date"] is None:
        lines += ["This is the first run, so there is no previous run to compare with yet.", ""]
    else:
        lines += [f"Compared with the previous run on {c['previous_date']}.", ""]
    lines += [f"## Biggest moves since the previous run (top {TOP_N})",
              "Move = percent change in price_usd from the previous run to this run, ranked by size.", ""]
    if c["top"]:
        lines += ["| Item | Source | Old price | New price | Move |", "|---|---|---:|---:|---:|"]
        for m in c["top"]:
            lines.append(f"| {m['item']} | {m['source']} | {_usd(m['old_price'])} | "
                         f"{_usd(m['new_price'])} | {m['move_pct']:+.2f}% |")
    else:
        lines.append("_No moves to report._")
    lines += ["", f"## Items that appeared ({len(c['appeared'])})"]
    lines += [f"- {r['item']} (`{r['item_id']}`)" for r in c["appeared"]] or ["_None._"]
    lines += ["", f"## Items that disappeared ({len(c['disappeared'])})"]
    lines += [f"- {r['item']} (`{r['item_id']}`)" for r in c["disappeared"]] or ["_None._"]
    return "\n".join(lines) + "\n"


def update_daily_issue(date, rows):
    repo = os.environ["GITHUB_REPOSITORY"]
    subprocess.run(["gh", "label", "create", LABEL, "--repo", repo, "--color", "1F6FEB",
                    "--description", "Daily Data Tracker report", "--force"], check=False)
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(issue_body(date, rows))
        body_file = f.name

    issues = json.loads(_gh("issue", "list", "--repo", repo, "--label", LABEL, "--state", "all",
                            "--limit", "200", "--json", "number,title,state"))
    today = [i for i in issues if i["title"] == date]
    if today:
        # A second run on the same day updates that day's issue.
        number = str(today[0]["number"])
        _gh("issue", "edit", number, "--repo", repo, "--body-file", body_file)
        if today[0]["state"] != "OPEN":
            _gh("issue", "reopen", number, "--repo", repo)
    else:
        url = _gh("issue", "create", "--repo", repo, "--title", date, "--label", LABEL,
                  "--body-file", body_file).strip()
        number = url.rstrip("/").split("/")[-1]

    for i in issues:
        if i["state"] == "OPEN" and i["title"] != date:
            _gh("issue", "close", str(i["number"]), "--repo", repo,
                "--comment", f"Closed by the {date} run.")
    print(f"issue #{number} updated for {date}")
