"""Conversion of each source to the common columns."""

import json

import pytest

from tracker.sources import COLUMNS, KRAKEN_PAIRS, SOURCES, convert

COINGECKO_RAW = json.dumps([
    {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "current_price": 59540,
     "market_cap": 1197449171275, "market_cap_rank": 1, "total_volume": 31027461216,
     "high_24h": 60556, "low_24h": 57848, "price_change_percentage_24h": -0.30685},
    {"id": "tether", "symbol": "usdt", "name": "Tether", "current_price": 0.998912,
     "market_cap": None, "market_cap_rank": 3, "total_volume": 5e10,
     "high_24h": 1.0, "low_24h": 0.997, "price_change_percentage_24h": None},
    {"id": "not-tracked", "symbol": "zzz", "name": "Not Tracked", "current_price": 1},
]).encode()

KRAKEN_RAW = json.dumps({"error": [], "result": {
    "XXBTZUSD": {"c": ["59453.80000", "0.1"], "v": ["6491.1", "6600.0"], "p": ["59000.0", "59500.0"],
                 "t": [40000, 41000], "l": ["57800.0", "57700.0"], "h": ["60500.0", "60600.0"],
                 "o": "59954.0"},
    "NOTTRACKED": {"c": ["1", "1"], "v": ["1", "1"], "p": ["1", "1"], "t": [1, 1],
                   "l": ["1", "1"], "h": ["1", "1"], "o": "1"},
}}).encode()


def test_coingecko_conversion():
    rows = convert("coingecko", COINGECKO_RAW, "2026-12-01")
    assert [r["item_id"] for r in rows] == ["coingecko:bitcoin", "coingecko:tether"]
    btc = rows[0]
    assert set(btc) == set(COLUMNS)
    assert list(COLUMNS[:4]) == ["date", "item_id", "item", "source"]
    assert btc["date"] == "2026-12-01"
    assert btc["item"] == "Bitcoin"
    assert btc["source"] == "coingecko"
    assert btc["symbol"] == "BTC"
    assert btc["price_usd"] == "59540"
    assert btc["change_24h_pct"] == "-0.30685"
    assert btc["market_cap_usd"] == "1197449171275"
    assert btc["market_cap_rank"] == "1"
    assert btc["volume_24h_usd"] == "31027461216"
    assert btc["high_24h_usd"] == "60556" and btc["low_24h_usd"] == "57848"
    assert btc["trades_24h"] == ""  # CoinGecko does not report trades
    # A value the source does not report is left empty.
    assert rows[1]["market_cap_usd"] == "" and rows[1]["change_24h_pct"] == ""


def test_kraken_conversion():
    rows = convert("kraken", KRAKEN_RAW, "2026-12-01")
    assert len(rows) == 1  # only tracked pairs are kept
    r = rows[0]
    assert set(r) == set(COLUMNS)
    assert r["item_id"] == "kraken:btc-usd"
    assert r["item"] == "Bitcoin (Kraken BTC/USD)"
    assert r["source"] == "kraken"
    assert r["symbol"] == "BTC"
    assert r["price_usd"] == "59453.8"
    assert r["high_24h_usd"] == "60600" and r["low_24h_usd"] == "57700"
    assert r["volume_24h_usd"] == "392700000"  # 6600 coins * $59,500 average price
    assert r["trades_24h"] == "41000"
    # Kraken does not report these, so they are left empty.
    assert r["change_24h_pct"] == "" and r["market_cap_usd"] == "" and r["market_cap_rank"] == ""


def test_kraken_error_is_a_failure():
    with pytest.raises(ValueError):
        convert("kraken", json.dumps({"error": ["EGeneral:Too many requests"]}).encode(), "2026-12-01")


def test_coingecko_error_is_a_failure():
    with pytest.raises(ValueError):
        convert("coingecko", json.dumps({"status": {"error_code": 429}}).encode(), "2026-12-01")


def test_every_source_has_a_converter_and_at_least_ten_items():
    from tracker.sources import COINGECKO_IDS, CONVERTERS
    assert {s["name"] for s in SOURCES} <= set(CONVERTERS)
    assert len(COINGECKO_IDS) >= 10 and len(KRAKEN_PAIRS) >= 10
