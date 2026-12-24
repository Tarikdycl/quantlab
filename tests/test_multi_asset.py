"""Offline tests using synthetic daily bars, without writing to real outputs."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import multi_asset as market
import pipeline


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2025, 6, 10, 20, tzinfo=market.ET)
        days = pipeline.CAL.sessions_in_range("2022-01-03", "2025-06-10")
        self.bars = pd.DataFrame(100.0, index=days, columns=pipeline.COLS)

    def test_configured_universe(self):
        names = market.symbols(market.CONFIG)
        result = market.build_market(names, self.now, lambda _: self.bars)
        self.assertEqual(list(result["assets"]), names)
        self.assertEqual(result["as_of"], "2025-06-10")
        json.dumps(result, allow_nan=False)

    def test_relative_return_and_cutoff(self):
        stock = self.bars.copy()
        stock.iloc[-1] *= 1.1
        data = {"SPY": self.bars, "QQQ": stock}
        result = market.build_market(data, self.now, data.get)
        key = "excess_ret_20_vs_spy"
        self.assertAlmostEqual(result["assets"]["QQQ"]["features"][key], 0.1)
        early = market.build_market(data, self.now.replace(hour=12), data.get)
        self.assertEqual(early["as_of"], "2025-06-09")
        self.assertEqual(early["assets"]["QQQ"]["features"][key], 0)

    def test_bad_symbol_aborts_batch(self):
        for bad in [self.bars.iloc[:-1], self.bars.assign(Volume=np.nan)]:
            data = {"SPY": self.bars, "AMD": bad}
            with self.assertRaisesRegex(ValueError, "AMD"):
                market.build_market(data, self.now, data.get)

    def test_failed_refresh_invalidates_previous_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pipeline, "OUT", Path(tmp)):
            target = Path(tmp) / market.OUTPUT
            target.write_text('{"status": "ok"}')
            with patch.object(market, "download", side_effect=TimeoutError("offline")), \
                    patch("sys.stderr"):
                self.assertEqual(market.main(), 1)
            self.assertEqual(json.loads(target.read_text())["status"], "unavailable")

    def test_config_requires_unique_symbols_and_spy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            for names in [["QQQ"], ["SPY", "SPY"], ["SPY", ""]]:
                path.write_text(json.dumps({"test": names}))
                with self.assertRaises(ValueError):
                    market.symbols(path)


if __name__ == "__main__":
    unittest.main()
