"""The sources the tool downloads and how each one becomes rows with the common columns.

Both sources are public JSON endpoints that need no login and no API key.

Each source has:
  name     short id used in raw file names (data/raw/<date>/<name>.json.gz)
  format   the format the source returns ("json"); the raw file keeps it as is
  url      the request, which asks only for the items tracked
  active   False stops the daily run from calling it, but its old raw files
           still build into the history
"""

import json
import urllib.request

USER_AGENT = "data-tracker (student project; GitHub Actions)"

# CoinGecko: 15 coins, requested by CoinGecko id. The item_id is "coingecko:<id>".
COINGECKO_IDS = [
    "bitcoin", "ethereum", "tether", "ripple", "binancecoin", "solana", "usd-coin",
    "dogecoin", "cardano", "tron", "chainlink", "avalanche-2", "stellar", "litecoin",
    "polkadot",
]

# Kraken: 12 USD trading pairs. Kraken's pair key -> (item_id suffix, item name, symbol).
KRAKEN_PAIRS = {
    "XXBTZUSD": ("btc-usd", "Bitcoin (Kraken BTC/USD)", "BTC"),
    "XETHZUSD": ("eth-usd", "Ethereum (Kraken ETH/USD)", "ETH"),
    "SOLUSD": ("sol-usd", "Solana (Kraken SOL/USD)", "SOL"),
    "XXRPZUSD": ("xrp-usd", "XRP (Kraken XRP/USD)", "XRP"),
    "ADAUSD": ("ada-usd", "Cardano (Kraken ADA/USD)", "ADA"),
    "XDGUSD": ("doge-usd", "Dogecoin (Kraken DOGE/USD)", "DOGE"),
    "DOTUSD": ("dot-usd", "Polkadot (Kraken DOT/USD)", "DOT"),
    "XLTCZUSD": ("ltc-usd", "Litecoin (Kraken LTC/USD)", "LTC"),
    "LINKUSD": ("link-usd", "Chainlink (Kraken LINK/USD)", "LINK"),
    "AVAXUSD": ("avax-usd", "Avalanche (Kraken AVAX/USD)", "AVAX"),
    "ATOMUSD": ("atom-usd", "Cosmos (Kraken ATOM/USD)", "ATOM"),
    "XXLMZUSD": ("xlm-usd", "Stellar (Kraken XLM/USD)", "XLM"),
}

SOURCES = [
    {
        "name": "coingecko",
        "format": "json",
        "url": ("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids="
                + ",".join(COINGECKO_IDS)
                + "&order=market_cap_desc&per_page=50&page=1&price_change_percentage=24h"),
    },
    {
        "name": "kraken",
        "format": "json",
        "url": "https://api.kraken.com/0/public/Ticker?pair=" + ",".join(KRAKEN_PAIRS),
    },
]

# The common columns of data/history.csv, in order. The first four are fixed by the assignment.
COLUMNS = [
    "date", "item_id", "item", "source",
    "symbol", "quote_currency",
    "price_usd", "change_24h_pct", "high_24h_usd", "low_24h_usd",
    "volume_24h_usd", "market_cap_usd", "market_cap_rank", "trades_24h",
]
NUMERIC = ["price_usd", "change_24h_pct", "high_24h_usd", "low_24h_usd",
           "volume_24h_usd", "market_cap_usd", "market_cap_rank", "trades_24h"]


def fetch(source, timeout=60):
    """Download one source and return the raw bytes exactly as it sent them."""
    req = urllib.request.Request(source["url"], headers={"User-Agent": USER_AGENT,
                                                         "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _num(value):
    """A number as a string for the CSV, or "" when the source does not report it."""
    if value is None or value == "":
        return ""
    x = float(value)
    if x == int(x) and abs(x) < 1e15:
        return str(int(x))
    return repr(x)


def convert_coingecko(raw_bytes, date):
    data = json.loads(raw_bytes)
    if not isinstance(data, list):
        raise ValueError(f"coingecko: expected a list, got {str(data)[:200]}")
    rows = []
    for coin in data:
        if coin.get("id") not in COINGECKO_IDS:
            continue  # keep only the coins tracked
        rows.append({
            "date": date,
            "item_id": f"coingecko:{coin['id']}",
            "item": coin.get("name") or coin["id"],
            "source": "coingecko",
            "symbol": (coin.get("symbol") or "").upper(),
            "quote_currency": "USD",
            "price_usd": _num(coin.get("current_price")),
            "change_24h_pct": _num(coin.get("price_change_percentage_24h")),
            "high_24h_usd": _num(coin.get("high_24h")),
            "low_24h_usd": _num(coin.get("low_24h")),
            "volume_24h_usd": _num(coin.get("total_volume")),
            "market_cap_usd": _num(coin.get("market_cap")),
            "market_cap_rank": _num(coin.get("market_cap_rank")),
            "trades_24h": "",
        })
    return rows


def convert_kraken(raw_bytes, date):
    data = json.loads(raw_bytes)
    if data.get("error"):
        raise ValueError(f"kraken: {data['error']}")
    rows = []
    for key, t in (data.get("result") or {}).items():
        if key not in KRAKEN_PAIRS:
            continue  # keep only the pairs tracked
        suffix, name, symbol = KRAKEN_PAIRS[key]
        last = float(t["c"][0])
        vwap_24h = float(t["p"][1])
        base_volume_24h = float(t["v"][1])
        rows.append({
            "date": date,
            "item_id": f"kraken:{suffix}",
            "item": name,
            "source": "kraken",
            "symbol": symbol,
            "quote_currency": "USD",
            "price_usd": _num(last),
            "change_24h_pct": "",   # Kraken does not report a 24-hour change
            "high_24h_usd": _num(t["h"][1]),
            "low_24h_usd": _num(t["l"][1]),
            # Kraken reports volume in coins; times the 24-hour average price gives US dollars.
            "volume_24h_usd": _num(round(base_volume_24h * vwap_24h, 2)),
            "market_cap_usd": "",   # not reported by Kraken
            "market_cap_rank": "",  # not reported by Kraken
            "trades_24h": _num(t["t"][1]),
        })
    return rows


CONVERTERS = {"coingecko": convert_coingecko, "kraken": convert_kraken}


def convert(source_name, raw_bytes, date):
    """One raw file -> one row per item for that day, with the common columns, no duplicates."""
    rows = CONVERTERS[source_name](raw_bytes, date)
    seen = {}
    for r in rows:
        seen.setdefault(r["item_id"], r)
    return list(seen.values())


def active_sources():
    return [s for s in SOURCES if s.get("active", True)]


def source_by_name(name):
    for s in SOURCES:
        if s["name"] == name:
            return s
    raise KeyError(name)
