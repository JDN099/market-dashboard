import json
import unittest
from datetime import date, datetime, timezone
from unittest.mock import Mock

from scripts.weekly import refresh


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 1, 20, 17, tzinfo=timezone.utc)
        self.ref = "2027-01-20T15:30|Crude Oil Inventories"
        self.values = {"forecast": "-1.2M", "previous": "2.1M"}
        self.data = {"2027/01": {"macro": {self.ref: {}}, "figures": {self.ref: self.values}}}

    def crude(self, observations):
        return json.dumps({"response":{"data":[dict(period=d, value=n, series="WCESTUS1",
                          units="MBBL", duoarea="NUS", process="SAX") for d,n in observations]}})

    def test_negative_change_and_cached_result(self):
        download = Mock(return_value=self.crude([("2027-01-15", 400001), ("2027-01-08", 400850)]))
        refresh(self.data, self.now, download)
        self.assertEqual(self.values["actual"], "-0.849M")
        self.assertEqual(self.values["forecast"], "-1.2M")
        self.assertEqual(self.values["previous"], "2.1M")
        refresh(self.data, self.now, download)
        download.assert_called_once()

    def test_wrong_week_and_outage(self):
        refresh(self.data, self.now, lambda _: self.crude([("2027-01-08", 430000), ("2027-01-01", 401000)]))
        refresh(self.data, self.now, Mock(side_effect=OSError()))
        self.assertNotIn("actual", self.values)

    def test_before_release(self):
        download = Mock()
        refresh(self.data, self.now.replace(hour=13), download)
        download.assert_not_called()
