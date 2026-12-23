import json
import unittest
from contextlib import contextmanager
from datetime import date, datetime, timezone
from unittest.mock import patch

import app
from services.economic_calendar import snapshot
from services.market_data import SharedMarketDataService, MarketDataUnavailable
from tests.test_market_data import FakeProvider


class ResilienceTests(unittest.TestCase):
    def test_instances_share_budget_and_cached_data(self):
        state = {}

        @contextmanager
        def transaction(_provider):
            copy = json.loads(json.dumps(state))
            yield copy
            state.update(copy)

        provider = FakeProvider()
        with patch("services.market_data.shared_state", transaction):
            left = SharedMarketDataService(provider=provider)
            right = SharedMarketDataService(provider=provider)
            left.get_quotes(["SPY", "QQQ", "IWM", "DIA", "GLD", "USO"])
            self.assertEqual(right.get_quote("SPY")["price"], 100)
            self.assertEqual(right.get_history("SPY"), left.get_history("SPY"))
            left.get_quote("BTC/USD")
            with self.assertRaises(MarketDataUnavailable) as raised:
                right.get_quote("EUR/USD")
            self.assertEqual(raised.exception.state, "rate_limited")
            self.assertEqual(len(provider.quote_calls), 2)
            self.assertEqual(len(provider.history_calls), 1)

    def test_news_rechecks_window_on_cache_hit(self):
        now = datetime(2026, 12, 22, tzinfo=timezone.utc).timestamp()
        rows = [{"published_at": stamp} for stamp in (
            "2026-12-21T00:01:00Z", "2026-11-20T00:00:00Z", "invalid",
            "2026-12-21T23:00:00Z", "2026-12-23T00:00:00Z")]
        with patch("app.fetch_news", return_value=rows) as fetch, patch(
                "app.time.time", side_effect=[now, now + 120]):
            cache = {}
            self.assertEqual(app.cached_news(cache, "24:1", 24, 1), [rows[3], rows[0]])
            self.assertEqual(app.cached_news(cache, "24:1", 24, 1), [rows[3]])
            fetch.assert_called_once()

    def test_snapshot_distinguishes_empty_from_uncovered(self):
        def lookup(day):
            return snapshot.lookup(day, day, ["US"], ["low", "medium", "high"])
        self.assertIsNone(lookup(date(2027, 1, 4)))
        self.assertEqual(lookup(date(2026, 12, 22)).events, [])
        result = lookup(date(2026, 12, 30))
        self.assertTrue(result.stale)
        self.assertEqual(result.events[0].scheduled_at.hour, 15)
