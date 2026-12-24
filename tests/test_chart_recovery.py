import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

import app
from services.market_data import SharedMarketDataService, MarketDataUnavailable


class ChartRecoveryTests(unittest.TestCase):
    def test_next_credit_is_usable_without_another_minute_of_waiting(self):
        now = [1000]
        provider = Mock()
        points = [{"time": "2026-12-23", "close": 100}]
        provider.fetch_histories.return_value = ({"SPY": points}, {})
        service = SharedMarketDataService(clock=lambda: now[0], provider=provider)
        state = {"credits": [941] * 8}
        with patch("services.market_data.shared_state", side_effect=lambda _: nullcontext(state)):
            with self.assertRaises(MarketDataUnavailable):
                service.get_history("SPY")
            provider.fetch_histories.assert_not_called()
            now[0] += 2
            self.assertEqual(service.get_history("SPY"), points)
            provider.fetch_histories.assert_called_once()

    def test_old_range_only_when_compatible(self):
        points = [{"time": "2026-12-23", "close": 100}]
        service = SharedMarketDataService(clock=lambda: 1000)
        state = {"credits": [990] * 8, "_history": [[["SPY", "1mo", "1d"], 900, points]]}
        with patch("services.market_data.shared_state", side_effect=lambda _: nullcontext(state)):
            self.assertEqual(service.get_history("SPY"), points)
            self.assertEqual(service.get_history_state("SPY"), "stale")
            with self.assertRaises(MarketDataUnavailable):
                service.get_history("SPY", "1y", "1d")

    def test_chart_statuses(self):
        client = app.app.test_client()
        for reason, expected in [("rate_limited", 429), ("unavailable", 503)]:
            failure = MarketDataUnavailable("no data", state=reason)
            with patch.object(app.market_data, "get_history", side_effect=failure):
                response = client.get("/api/history?symbol=SPY")
                self.assertEqual(response.status_code, expected)
                self.assertEqual(response.headers["Retry-After"], "61")
            msg = "History rate limited" if expected == 429 else "History unavailable"
            with patch.object(app.market_data, "get_intraday_histories", return_value=({}, {"SPY": msg})):
                response = client.get("/api/history/batch?symbols=SPY")
                self.assertEqual(response.status_code, expected)
