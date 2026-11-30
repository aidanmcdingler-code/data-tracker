"""History logic: building from raw files, missing sources, sort order, a second run on the
same day, and the status file."""

import gzip
import json

import pytest

from tracker import build, run
from tracker.sources import COLUMNS


def cg(*coins):
    return json.dumps([{"id": cid, "symbol": cid[:3], "name": cid.title(), "current_price": price,
                        "market_cap": 1000, "market_cap_rank": 1, "total_volume": 10,
                        "high_24h": price, "low_24h": price, "price_change_percentage_24h": 1.5}
                       for cid, price in coins]).encode()


def kr(price):
    return json.dumps({"error": [], "result": {"XXBTZUSD": {
        "c": [str(price), "1"], "v": ["1", "2"], "p": ["1", "3"], "t": [1, 5],
        "l": ["1", "1"], "h": ["1", "1"], "o": "1"}}}).encode()


def write_raw(raw_dir, date, name, raw):
    d = raw_dir / date
    d.mkdir(parents=True, exist_ok=True)
    with gzip.open(d / f"{name}.json.gz", "wb") as f:
        f.write(raw)


def test_one_row_per_item_per_day_sorted_by_date_then_item(tmp_path):
    write_raw(tmp_path, "2026-12-02", "coingecko", cg(("solana", 70), ("bitcoin", 60000)))
    write_raw(tmp_path, "2026-12-01", "coingecko", cg(("bitcoin", 59000), ("solana", 72)))
    write_raw(tmp_path, "2026-12-01", "kraken", kr(59100))
    rows = build.build_history(tmp_path)
    keys = [(r["date"], r["item_id"]) for r in rows]
    assert keys == [("2026-12-01", "coingecko:bitcoin"), ("2026-12-01", "coingecko:solana"),
                    ("2026-12-01", "kraken:btc-usd"),
                    ("2026-12-02", "coingecko:bitcoin"), ("2026-12-02", "coingecko:solana")]
    assert len(set(keys)) == len(keys)


def test_day_with_no_raw_file_for_a_source_has_no_rows_from_it(tmp_path):
    write_raw(tmp_path, "2026-12-01", "coingecko", cg(("bitcoin", 1)))
    write_raw(tmp_path, "2026-12-01", "kraken", kr(1))
    write_raw(tmp_path, "2026-12-02", "coingecko", cg(("bitcoin", 2)))  # kraken failed that day
    rows = build.build_history(tmp_path)
    assert [r["item_id"] for r in rows if r["date"] == "2026-12-02"] == ["coingecko:bitcoin"]


def test_rebuild_gives_the_same_file(tmp_path):
    raw = tmp_path / "raw"
    write_raw(raw, "2026-12-01", "coingecko", cg(("bitcoin", 1), ("ethereum", 2)))
    write_raw(raw, "2026-12-02", "kraken", kr(3))
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    build.write_history(build.build_history(raw), a)
    build.write_history(build.build_history(raw), b)
    assert a.read_bytes() == b.read_bytes()
    assert a.read_text(encoding="utf-8").splitlines()[0] == ",".join(COLUMNS)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Point the pipeline at a temporary data folder and fake the downloads."""
    monkeypatch.setattr(build, "RAW", str(tmp_path / "raw"))
    monkeypatch.setattr(build, "RUNS", str(tmp_path / "runs"))
    responses = {}
    monkeypatch.setattr(run, "fetch_with_retry", lambda source: responses[source["name"]]())
    return tmp_path, responses


def test_second_run_on_the_same_day_replaces_that_days_raw_files(sandbox):
    tmp, responses = sandbox
    responses["coingecko"] = lambda: cg(("bitcoin", 100), ("ethereum", 10))
    responses["kraken"] = lambda: kr(100)
    first = run.fetch_all("2026-12-01")
    assert all(r["ok"] for r in first)

    # Second run the same day: new prices, and Kraken fails this time.
    responses["coingecko"] = lambda: cg(("bitcoin", 105), ("ethereum", 11))

    def fail():
        raise OSError("timed out")
    responses["kraken"] = fail
    second = run.fetch_all("2026-12-01")
    assert [(r["name"], r["ok"]) for r in second] == [("coingecko", True), ("kraken", False)]

    files = sorted(p.name for p in (tmp / "raw" / "2026-12-01").iterdir())
    assert files == ["coingecko.json.gz"]  # replaced, and the failed source wrote no file
    rows = build.build_history(build.RAW)
    assert [(r["item_id"], r["price_usd"]) for r in rows] == [
        ("coingecko:bitcoin", "105"), ("coingecko:ethereum", "11")]  # one row per item, latest values


def test_failed_source_does_not_stop_the_run(sandbox):
    tmp, responses = sandbox

    def fail():
        raise OSError("HTTP 429")
    responses["coingecko"] = fail
    responses["kraken"] = lambda: kr(5)
    results = run.fetch_all("2026-12-03")
    assert [(r["name"], r["ok"], r["count"]) for r in results] == [("coingecko", False, 0), ("kraken", True, 1)]
    assert (tmp / "raw" / "2026-12-03" / "kraken.json.gz").exists()
    assert not (tmp / "raw" / "2026-12-03" / "coingecko.json.gz").exists()


def test_raw_file_keeps_the_source_bytes(sandbox):
    tmp, responses = sandbox
    raw = cg(("bitcoin", 1))
    responses["coingecko"] = lambda: raw
    responses["kraken"] = lambda: kr(1)
    run.fetch_all("2026-12-01")
    with gzip.open(tmp / "raw" / "2026-12-01" / "coingecko.json.gz", "rb") as f:
        assert f.read() == raw


def test_status_counts(tmp_path):
    write_raw(tmp_path, "2026-12-01", "coingecko", cg(("bitcoin", 1), ("ethereum", 1)))
    write_raw(tmp_path, "2026-12-02", "coingecko", cg(("bitcoin", 1), ("solana", 1)))
    rows = build.build_history(tmp_path)
    dates = build.raw_dates(tmp_path)
    sources = [{"name": "coingecko", "ok": True, "count": 2}]
    s = build.build_status(rows, "2026-12-02T14:00:00Z", "2026-12-02", sources, dates)
    assert s == {"run_time": "2026-12-02T14:00:00Z", "first_run_date": "2026-12-01",
                 "days_with_success": 2, "items": 2, "new_today": 1, "gone_today": 1,
                 "sources": sources}
    # A run that got no raw files reports 0 items for its own date.
    s3 = build.build_status(rows, "2026-12-03T14:00:00Z", "2026-12-03", [], dates)
    assert s3["items"] == 0 and s3["days_with_success"] == 2
