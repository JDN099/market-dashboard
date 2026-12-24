import unittest
from datetime import datetime, timezone, timedelta
from services.economic_calendar.published import read


class PublishedTests(unittest.TestCase):
    def test_partial_or_old_months_have_warnings(self):
        now = datetime(2027, 1, 8, 15, tzinfo=timezone.utc)
        month = {"checked": now.isoformat(), "rows": [["2027-01-08T13:30", "Employment Situation"]]}
        def result():
            return read({"2027/01": month}, now.date(), now.date(), ["US"], ["high"], now)
        self.assertFalse(result().stale)
        month.update(source="FRED", verified_titles=["Employment Situation"])
        self.assertIn("selected releases", result().warning)
        self.assertEqual(result().events[0].source, "BLS via FRED")
        month.update(source="BLS", checked=(now - timedelta(days=3)).isoformat())
        self.assertTrue(result().stale)
        month["rows"][0][0] = "2027-02-08T13:30"
        with self.assertRaises(ValueError):
            result()

    def test_macro_time_filter_and_zero(self):
        now = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)
        ref = "2026-12-23T13:30|Core PCE Price Index"
        month = {"checked": now.isoformat(), "rows": [["2026-12-23T15:00", "Real Earnings"]],
                 "macro": {ref: {"impact": "high", "source": "Economy Facts"}},
                 "figures": {ref: {"actual": "0.0%", "forecast": "0.2%", "previous": "0.3%"}}}
        def result(at):
            return read({"2026/12": month}, now.date(), now.date(), ["US"], ["high"], at).events
        self.assertEqual(result(now)[0].actual, "0.0%")
        self.assertEqual(result(now)[0].forecast, "0.2%")
        self.assertEqual(result(now)[0].previous, "0.3%")
        month["checked"] = now.replace(hour=10).isoformat()
        self.assertIsNone(result(now.replace(hour=12))[0].actual)

    def test_schedule_confirmation_is_specific_to_a_release(self):
        now = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
        old = (now - timedelta(days=7)).isoformat()
        ref = "2026-12-23T13:30|Core PCE Price Index"
        month = {"checked": now.isoformat(), "generated": old, "source": "Economy Facts",
                 "rows": [["2026-12-23T13:30", "Employment Situation"]],
                 "macro": {ref: {"impact": "high", "source": "Economy Facts"}},
                 "figures": {ref: {"schedule_confirmed": now.isoformat()}}}
        result = read({"2026/12": month}, now.date(), now.date(), ["US"], ["high"], now)
        self.assertTrue(result.stale)
        self.assertTrue(result.events[0].timing_uncertain)
        self.assertFalse(result.events[1].timing_uncertain)
        self.assertLess(result.last_updated, result.refresh_attempt)
