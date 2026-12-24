"""Publish a single, session-aligned research snapshot for US equities and ETFs."""
import json
import re
import sys
from datetime import datetime

from pipeline import BASE, ET, cutoff, features, publish, validate

CONFIG = BASE / "config" / "assets.json"
OUTPUT = "market_snapshot.json"
SCHEMA = "quantlab.market.v1"


def symbols(path):
    groups = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(groups, dict) or not all(isinstance(v, list) for v in groups.values()):
        raise ValueError("Expected named groups of ticker lists")
    names = [s for group in groups.values() for s in group]
    if any(not isinstance(s, str) or not re.fullmatch(r"[A-Z][A-Z0-9.-]*", s) for s in names):
        raise ValueError("Use uppercase US ticker symbols")
    if "SPY" not in names or len(set(names)) != len(names):
        raise ValueError("Include SPY and list each symbol exactly once")
    return names


def download(symbol):
    import yfinance as yf

    return yf.Ticker(symbol).history(
        period="5y", interval="1d", auto_adjust=False, timeout=30, raise_errors=True
    )


def build_market(names, now, fetch):
    end = cutoff(now)
    assets = {}
    for symbol in names:
        try:
            prices = validate(fetch(symbol), end)
            metrics = features(prices).iloc[-1].to_dict()
        except Exception as exc:
            raise ValueError(f"{symbol}: {exc}") from exc
        assets[symbol] = {"bar": prices.iloc[-1].to_dict(), "features": metrics}

    benchmark = assets["SPY"]["features"]["ret_20"]
    for asset in assets.values():
        metrics = asset["features"]
        metrics["excess_ret_20_vs_spy"] = metrics["ret_20"] - benchmark

    return {
        "schema": SCHEMA,
        "status": "ok",
        "scope": "research_only",
        "as_of": end.date().isoformat(),
        "generated_at": now.isoformat(),
        "benchmark": "SPY",
        "units": "USD, shares, decimal returns, daily sample volatility, RSI 0-100",
        "assets": assets,
    }


def main():
    # Invalidate yesterday's result before any network access.
    publish(OUTPUT, {"schema": SCHEMA, "status": "unavailable", "scope": "research_only"})
    try:
        packet = build_market(symbols(CONFIG), datetime.now(ET), download)
        packet["source"] = "Yahoo Finance via yfinance"
        if packet["as_of"] != cutoff(datetime.now(ET)).date().isoformat():
            raise ValueError("Trading session changed during download. Run again.")
        publish(OUTPUT, packet)
    except Exception as exc:
        print(f"Market update failed: {exc}", file=sys.stderr)
        return 1
    print(f"{packet['as_of']} | {len(packet['assets'])} symbols | outputs/{OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
