from unittest import TestCase
from unittest.mock import patch

from app import app
from services import analytics


class AnalyticsTests(TestCase):
    @patch.object(analytics, "write")
    def test_private_daily_id(self, write):
        for _ in range(2):
            analytics.record_event("markets", "private-cookie")
        first, second = write.call_args_list
        self.assertEqual(first.args[1][2], second.args[1][2])
        self.assertNotIn("private-cookie", str(first))
        self.assertFalse(analytics.record_event("unknown", "private-cookie"))
        self.assertEqual(write.call_count, 2)

    @patch.object(analytics, "record_event")
    def test_events(self, record):
        client = app.test_client()

        def send(data, site="same-origin", **headers):
            return client.post("/analytics/event", data=data, content_type="text/plain",
                               headers={"Sec-Fetch-Site": site, **headers}).status_code

        self.assertEqual(send("sentiment", "cross-site"), 400)
        self.assertEqual(send("private query"), 400)
        self.assertEqual(send("watchlist.add"), 400)
        self.assertEqual(send("markets", DNT="1"), 204)
        record.assert_not_called()
        self.assertEqual(send("sentiment.method"), 204)
        record.assert_called_once()

    @patch.object(analytics, "write")
    def test_api(self, write):
        analytics.record_api("/search?q=private", 200, 45)
        write.assert_not_called()
        analytics.record_api("/api/quotes", 503, 1200)
        self.assertEqual(write.call_args.args[1][1:], ("/api/quotes", 503, 1200, 1200, 1))
