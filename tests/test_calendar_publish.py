import json
import unittest
from datetime import datetime, timezone

from scripts.economy_facts import parse


class ReleaseListTests(unittest.TestCase):
    now = datetime(2027, 4, 1, tzinfo=timezone.utc)
    event = dict(agency="bls", status="official", allDay=False, title="CPI report (March 2027)",
                 date="2027-04-13", startUtc="2027-04-13T12:30:00.000Z")

    def parse_events(self, *events):
        return parse(json.dumps(dict(generatedAt=self.now.isoformat(), events=events)), self.now)[0]

    def test_same_time_and_duplicates(self):
        events = self.parse_events(self.event, self.event, dict(self.event, title="Real Earnings (March 2027)"))
        self.assertEqual(events["2027/04"], {
            ("2027-04-13T12:30", "Consumer Price Index"), ("2027-04-13T12:30", "Real Earnings")})

    def test_new_year_and_unseen_release(self):
        event = dict(self.event, title="New BLS survey (2027)", date="2028-01-05", startUtc="2028-01-05T13:30:00Z")
        self.assertIn(("2028-01-05T13:30", "New BLS survey"), self.parse_events(event)["2028/01"])

    def test_ignore_other_sources_and_tentative(self):
        self.assertFalse(self.parse_events(dict(self.event, agency="fed"), dict(self.event, status="tentative")))

    def test_bad_time(self):
        with self.assertRaises(ValueError):
            self.parse_events(dict(self.event, date="2027-04-15"))
