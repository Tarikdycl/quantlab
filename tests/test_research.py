import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import research as r
from agents import providers


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2025, 6, 10, 20, tzinfo=r.ET)
        self.data = dict(status="ok", schema=r.market.SCHEMA, scope="research_only",
                         benchmark="SPY", as_of="2025-06-10", assets={})
        for name in ("SPY", "QQQ"):
            self.data["assets"][name] = dict(bar=dict.fromkeys(r.COLS, 100),
                features=dict.fromkeys(r.FEATURES + [r.EXCESS], 0.0))

    def test_unsafe_prose_never_reaches_report(self):
        self.data["assets"]["SPY"]["features"]["vol_20"] = 0.0133
        for bad in ("SPY satım önerisi", "RETURN\nSPY sat", "", None):
            result = r.observations(self.data, bad)
            self.assertNotIn("sat", result)
            self.assertIn("1.33%", result)
            self.assertIn("Standart sıralama", result)

    def test_model_only_orders_verified_facts(self):
        for choice, prefix in [("RETURN", "SPY"), ("VOLUME", "Son seansta"),
                               ("VOLATILITY", "En yüksek günlük")]:
            self.assertTrue(r.observations(self.data, choice).startswith(prefix))

    def test_reject_invalid(self):
        for changes in (dict(status="unavailable"), dict(as_of="2025-06-09"), dict(assets={})):
            with self.assertRaises(ValueError):
                r.make_table(self.data | changes, self.now, ["SPY", "QQQ"])
        for key in ("ret_20", r.EXCESS):
            self.data["assets"]["QQQ"]["features"][key] = float("nan") if key == "ret_20" else 1
            with self.assertRaises(ValueError):
                r.make_table(self.data, self.now, ["SPY", "QQQ"])
            self.data["assets"]["QQQ"]["features"][key] = 0

    @patch.dict("os.environ", {"OPENAI_API_KEY": ""})
    @patch("agents.providers.post")
    def test_no_key(self, post):
        with self.assertRaises(ValueError):
            providers.openai("test", "table")
        post.assert_not_called()

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-only"})
    @patch("agents.providers.post")
    def test_openai(self, post):
        post.return_value = {"status": "completed", "output": [{"type": "reasoning"},
            {"type": "message", "content": [{"type": "output_text", "text": "OK"}]}]}
        self.assertEqual(providers.openai("test", "table"), "OK")
        self.assertFalse(post.call_args.args[2]["store"])
        self.assertEqual(post.call_args.args[1], "/v1/responses")

    @patch("agents.providers.post")
    def test_ollama(self, post):
        post.return_value = {"done": True, "message": {"content": "OK"}}
        self.assertEqual(providers.ollama("test", "table"), "OK")
        self.assertEqual(post.call_args.args[3], {})
        post.return_value["done_reason"] = "length"
        with self.assertRaises(ValueError):
            providers.ollama("test", "table")

    @patch("builtins.print")
    @patch("agents.providers.post")
    @patch("research.datetime")
    @patch("research.market.symbols", return_value=["SPY", "QQQ"])
    def test_cli(self, symbols, clock, post, printer):
        clock.now.return_value = self.now
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(r, BASE=Path(tmp), OUT=Path(tmp)):
            (Path(tmp) / r.market.OUTPUT).write_text(json.dumps(self.data))
            with patch("sys.argv", ["research.py", "--dry-run"]):
                r.main()
            post.assert_not_called()
            with patch("sys.argv", ["research.py"]):
                post.side_effect = TimeoutError
                with self.assertRaises(TimeoutError):
                    r.main()
                post.assert_called_once()
                self.assertFalse((Path(tmp) / "reports").exists())
                post.side_effect = None
                post.return_value = {"done": True, "message": {"content": "Özet"}}
                r.main()
                report = (Path(tmp) / "reports/2025-06-10-ollama.md").read_text()
                self.assertNotIn("Özet", report)
                self.assertIn("Standart sıralama", report)
                self.assertIn("| QQQ |", report)
