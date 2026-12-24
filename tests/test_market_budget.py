import json
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from services.market_data import SharedMarketDataService
from tests.test_market_data import FakeProvider


class SharedBudgetTests(unittest.TestCase):
    def setUp(self):
        self.now = 100000
        self.provider = FakeProvider()
        self.state = {}

        @contextmanager
        def shared(_):
            copy = json.loads(json.dumps(self.state))
            yield copy
            self.state.update(copy)

        mock = patch("services.market_data.shared_state", shared)
        mock.start()
        self.addCleanup(mock.stop)

    def worker(self):
        return SharedMarketDataService(provider=self.provider, clock=lambda: self.now)

    def test_cold_dashboard_and_next_window(self):
        symbols = ["SPY", "QQQ", "IWM", "DIA", "GLD", "USO"]
        self.worker().get_quotes(symbols)
        for period in ["1mo", "3mo", "1y"]:
            self.assertTrue(self.worker().get_history("SPY", period))
        self.assertEqual(len(self.provider.history_calls), 1)
        hits, errors = self.worker().get_intraday_histories(symbols)
        self.assertEqual((len(hits), len(errors)), (1, 5))
        self.assertEqual(len(self.state["credits"]), 8)
        self.now += 62
        self.assertFalse(self.worker().get_intraday_histories(symbols)[1])
        self.assertEqual(len(self.state["credits"]), 13)
        self.worker().get_quotes(symbols)
        self.assertEqual(len(self.provider.quote_calls), 1)

    def test_daily_exhaustion_retains_labeled_cache(self):
        self.worker().get_quote("SPY")
        self.now += 1900
        self.state["credits"] = [self.now - 120] * 800
        self.assertTrue(self.worker().get_quote("SPY")["stale"])
        self.assertEqual(len(self.provider.quote_calls), 1)

    def test_chart_dates(self):
        from services.market_data import chart_window
        points = [{"time": day + "T15:00:00+00:00"} for day in (
            "2025-01-01", "2025-03-31", "2026-02-27", "2026-02-28", "2026-03-31")]
        self.assertEqual(chart_window(points, "1d"), points[-1:])
        self.assertEqual(chart_window(points, "1mo"), points[-2:])
        self.assertEqual(chart_window(points, "3mo"), points[-3:])
        self.assertEqual(chart_window(points, "1y"), points[1:])
