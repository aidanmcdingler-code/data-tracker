"""The move rule."""

from tracker.moves import TOP_N, compare_days, previous_date


def row(date, item_id, price):
    return {"date": date, "item_id": item_id, "item": item_id.title(), "source": item_id.split(":")[0],
            "price_usd": "" if price is None else str(price)}


def test_move_is_percent_change_in_price_ranked_by_size():
    rows = [row("2026-12-01", "a:up", 100), row("2026-12-02", "a:up", 103),
            row("2026-12-01", "a:down", 50), row("2026-12-02", "a:down", 45),
            row("2026-12-01", "a:flat", 10), row("2026-12-02", "a:flat", 10)]
    c = compare_days(rows, "2026-12-02")
    assert c["previous_date"] == "2026-12-01"
    assert [m["item_id"] for m in c["moves"]] == ["a:down", "a:up", "a:flat"]
    down = c["moves"][0]
    assert down["old_price"] == 50 and down["new_price"] == 45
    assert round(down["move_pct"], 6) == -10.0
    assert round(c["moves"][1]["move_pct"], 6) == 3.0


def test_previous_run_skips_days_with_no_rows():
    rows = [row("2026-12-01", "a:x", 100), row("2026-12-04", "a:x", 110)]
    assert previous_date(rows, "2026-12-04") == "2026-12-01"
    c = compare_days(rows, "2026-12-04")
    assert round(c["moves"][0]["move_pct"], 6) == 10.0


def test_appeared_and_disappeared():
    rows = [row("2026-12-01", "a:old", 1), row("2026-12-01", "a:both", 1),
            row("2026-12-02", "a:both", 1), row("2026-12-02", "a:new", 1)]
    c = compare_days(rows, "2026-12-02")
    assert [r["item_id"] for r in c["appeared"]] == ["a:new"]
    assert [r["item_id"] for r in c["disappeared"]] == ["a:old"]


def test_first_run_has_no_moves_and_nothing_appeared():
    c = compare_days([row("2026-12-01", "a:x", 1)], "2026-12-01")
    assert c["previous_date"] is None and c["moves"] == [] and c["appeared"] == []


def test_missing_price_is_skipped_and_top_n_is_kept():
    rows = []
    for i in range(TOP_N + 5):
        rows += [row("2026-12-01", f"a:{i:02d}", 100), row("2026-12-02", f"a:{i:02d}", 100 + i)]
    rows += [row("2026-12-01", "a:none", None), row("2026-12-02", "a:none", 5)]
    rows += [row("2026-12-01", "a:zero", 0), row("2026-12-02", "a:zero", 5)]
    c = compare_days(rows, "2026-12-02")
    assert "a:none" not in [m["item_id"] for m in c["moves"]]
    assert "a:zero" not in [m["item_id"] for m in c["moves"]]
    assert len(c["top"]) == TOP_N
    assert c["top"][0]["item_id"] == f"a:{TOP_N + 4:02d}"
