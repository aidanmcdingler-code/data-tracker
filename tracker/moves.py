"""The move rule: which items moved the most since the previous run.

The previous run is the latest earlier date in the history that has any rows.
An item's move is the percent change in its price_usd from its row on the previous
run date to its row on the latest date:

    move_pct = (new_price - old_price) / old_price * 100

Items are ranked by the size of the move (absolute value), largest first, and the
daily issue lists the top TOP_N with the old and new price. An item that has a row
on the latest date but none on the previous run date "appeared"; an item that had a
row on the previous run date but none on the latest date "disappeared".
"""

TOP_N = 10


def _price(row):
    try:
        return float(row["price_usd"])
    except (KeyError, TypeError, ValueError):
        return None


def previous_date(rows, date):
    earlier = sorted({r["date"] for r in rows if r["date"] < date})
    return earlier[-1] if earlier else None


def compare_days(rows, date):
    """Compare the rows of `date` with the rows of the previous run date."""
    prev = previous_date(rows, date)
    today = {r["item_id"]: r for r in rows if r["date"] == date}
    before = {r["item_id"]: r for r in rows if r["date"] == prev} if prev else {}
    moves = []
    for item_id, r in today.items():
        old = before.get(item_id)
        if old is None:
            continue
        p0, p1 = _price(old), _price(r)
        if p0 is None or p1 is None or p0 == 0:
            continue
        moves.append({
            "item_id": item_id, "item": r["item"], "source": r["source"],
            "old_price": p0, "new_price": p1,
            "move_pct": (p1 - p0) / p0 * 100,
        })
    moves.sort(key=lambda m: (-abs(m["move_pct"]), m["item_id"]))
    # Items only appear or disappear once there is a previous run to compare with.
    appeared = sorted(set(today) - set(before)) if prev else []
    disappeared = sorted(set(before) - set(today))
    return {
        "date": date, "previous_date": prev, "today_ids": sorted(today),
        "moves": moves, "top": moves[:TOP_N],
        "appeared": [today[i] for i in appeared],
        "disappeared": [before[i] for i in disappeared],
    }
