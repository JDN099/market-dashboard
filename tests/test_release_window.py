import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from scripts import release_window as rw


class WindowTests(unittest.TestCase):
    dt = datetime(2027, 1, 13, 13, 30, tzinfo=timezone.utc)

    def setUp(self):
        rw._cache.clear()
        self.due = [(self.dt, "Consumer Price Index"), (self.dt, "Core CPI")]

    def test_early_unavailable_late_and_cache(self):
        get = Mock(return_value='{"slug":"cpi","reports":[]}')
        with patch.object(rw, "monotonic", return_value=0) as clock:
            self.assertFalse(rw.collect(self.due, self.dt - timedelta(seconds=1), get))
            get.assert_not_called()
            self.assertFalse(rw.collect(self.due, self.dt, get))
            self.assertEqual(get.call_count, 2)
            clock.return_value = 30
            self.assertFalse(rw.collect(self.due, self.dt + timedelta(seconds=30), get))
            self.assertEqual(get.call_count, 2)
            clock.return_value = 120
            get.return_value = json.dumps(dict(slug="cpi", reports=[
                dict(releaseDate="2027-01-13", firstPublished=dict(mom=0,coreMom=-0.3))]))
            result = rw.collect(self.due, self.dt+timedelta(seconds=120), get)
            self.assertEqual(result[self.due[0]][0], "0.0%")
            self.assertEqual(result[self.due[1]][0], "-0.3%")
            self.assertEqual(rw.collect(self.due,self.dt+timedelta(seconds=180),get), result)
            self.assertEqual(get.call_count, 4)

    def test_exact_release_day_and_direction(self):
        text = "8:30 a.m. (ET) Wednesday, January 13, 2027 The Consumer Price Index for All Urban Consumers (CPI-U) fell 0.1 percent."
        self.assertEqual(rw.bls_values(text, self.dt)["Consumer Price Index"], "-0.1%")
        self.assertFalse(rw.bls_values(text, self.dt+timedelta(days=1)))

    def test_publication_and_outage(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"calendar.json"
            ref = "2027-01-13T13:30|Consumer Price Index"
            before = {"2027/01":{"rows":[ref.split("|")],"figures":{ref:{"forecast":"0.2%"}}}}
            path.write_text(json.dumps(before))
            with patch.object(rw, "lookup", side_effect=OSError()):
                rw.publish(path, self.dt)
            self.assertEqual(json.loads(path.read_text()), before)
            rw._cache.clear()
            with patch.object(rw, "lookup", return_value={"Consumer Price Index":("0.3%","BLS")}):
                rw.publish(path, self.dt+timedelta(minutes=2))
            metrics = json.loads(path.read_text())["2027/01"]["figures"][ref]
            self.assertEqual(metrics.pop("actual_updated"), (self.dt + timedelta(minutes=2)).isoformat())
            self.assertEqual(metrics, dict(actual="0.3%", forecast="0.2%", origin="BLS"))
