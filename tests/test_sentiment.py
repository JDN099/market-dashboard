from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import patch

from services.sentiment import summarize
from scripts import sentiment


class SentimentTests(TestCase):
    def setUp(self):
        self.now = datetime(2026,12,23,22,tzinfo=timezone.utc)
        self.items = dict(breadth=dict(up=200,down=200,flat=100,total=500),
                          sectors=dict(values={"a":1,"b":-1,"c":0}),
                          vix=dict(close=20,date="2026-12-23"),
                          momentum=dict(change=0,date="2026-12-23"))
        for item in self.items.values():
            item["checked"] = self.now.isoformat()

    def score(self):
        return summarize(dict(indicators=self.items), self.now)["score"]

    def test_neutral_and_bounds(self):
        self.assertEqual(self.score(),50)
        self.items["momentum"]["change"]=45
        self.items["vix"]["close"]=6
        self.assertEqual(self.score(),75)
        self.items["momentum"]["change"]=-31
        self.items["vix"]["close"]=72
        self.assertEqual(self.score(),25)

    def test_incomplete_or_stale_pauses_score(self):
        self.items["vix"]["date"]="2026-12-14"
        self.assertIsNone(self.score())
        self.items["vix"]["date"]="2026-12-23"
        self.items["breadth"]["checked"]=(self.now-timedelta(hours=37)).isoformat()
        self.assertIsNone(self.score())
        del self.items["breadth"]
        self.assertIsNone(self.score())

    def test_provider_validation(self):
        self.assertEqual(sentiment.pct("−1.20%"),-1.2)
        self.assertIsNone(sentiment.pct("—"))
        with patch.object(sentiment,"tables",return_value=[["% Change"]]):
            with self.assertRaises(ValueError):
                sentiment.breadth()
            with self.assertRaises(ValueError):
                sentiment.sectors()
