from unittest import TestCase
from unittest.mock import patch
from scripts.sentiment import archive
from services import headlines


class DashboardTests(TestCase):
    def test_topics_filter_before_pagination(self):
        rows = [{"title": name} for name in ["Gold", "Oil", "Silver", "Fed cuts rates"]]
        with patch.object(headlines, "_refresh", float("inf")), patch.object(headlines, "select", return_value=rows):
            self.assertEqual(headlines.headlines(24, 1, None, "banks"), rows[-1:])
            self.assertEqual(headlines.headlines(24, 1, None, "commodities"), rows[:3])

    def test_history_uses_eastern_dates_and_ignores_incomplete_data(self):
        stamp = "2026-12-24T02:30:00+00:00"
        history = {}
        publication = {"updated": stamp, "indicators": {}}
        archive(publication, history)
        self.assertEqual(history, {})
        for key, values in dict(breadth=dict(up=5, flat=0, total=10),
                                sectors=dict(values={"a": 0}), vix=dict(close=20),
                                momentum=dict(change=0)).items():
            publication["indicators"][key] = dict(values, checked=stamp)
        archive(publication, history)
        self.assertEqual(history, {"2026-12-23": 50})
