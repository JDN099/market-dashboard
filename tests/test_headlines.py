import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from services import headlines as news


class NewsTests(unittest.TestCase):
    def test_relevance_age_and_duplicates(self):
        now = 1800000000
        titles = ["Nasdaq falls as yields rise", "Tesla cuts guidance", "Apple iPhone review",
                  "Best stocks to buy", "Fed leaves rates unchanged", "Nasdaq falls as yields rise",
                  "Oil prices climb", "Bitcoin drops"]
        rows = [dict(title=t, url=str(i), published_at=datetime.fromtimestamp(
            now - age, timezone.utc).isoformat())
            for i, (t, age) in enumerate(zip(titles, [1,2,3,4,5,6,90000,-1]))]
        self.assertEqual([r["title"] for r in news.select(rows, now, 24)],
                         [titles[0], titles[4], titles[1]])
        self.assertEqual(len(news.select(rows, now, 168)), 4)

    def test_macro_over_sector_noise(self):
        now = 1800000000
        titles = ["Bill boosts grocery stocks", "Tesla cuts guidance",
                  "Treasury yield rises as inflation persists"]
        rows = [dict(title=t, url=str(i), published_at=datetime.fromtimestamp(
            now - i * 3600, timezone.utc).isoformat()) for i, t in enumerate(titles)]
        self.assertEqual(news.select(rows, now, 24), [rows[2], rows[1]])

    def test_independent_feed_and_cache(self):
        row = dict(title="Fed cuts rates", published_at=datetime.now(timezone.utc).isoformat(),
                   url="https://www.cnbc.com/a")
        with patch.object(news, "_rows", []), patch.object(news, "_refresh", 0), patch.object(
                news, "read_feed", return_value=[row]) as read:
            self.assertEqual(news.headlines(24, 1, list), [row])
            self.assertEqual(news.headlines(24, 2, list), [])
            self.assertEqual(read.call_count, len(news.FEEDS))
