import json
from unittest import TestCase
from unittest.mock import patch
from scripts.earnings import amount, parse
from services import earnings


class EarningsTests(TestCase):
    def test_numeric_results(self):
        rows = [{"symbol": "ABC", "epsForecast": "-$0.50", "eps": "($0.40)"},
                {"symbol": "DEF", "epsForecast": "$0", "eps": "0.00"},
                {"symbol": "XYZ", "epsForecast": "$1", "eps": "—"}]
        payload = {"data": {"rows": rows}}
        a,b,c = parse(payload)
        self.assertEqual(a["surprise"], 20)
        self.assertEqual(b["actual"], 0)
        self.assertIsNone(b["surprise"])
        self.assertIsNone(c["actual"])
        self.assertTrue(all(r["actual"] is None for r in parse(payload, True)))
        self.assertIsNone(amount("NaN"))

    def test_last_success_survives_outage(self):
        sample = {"updated":"2026-12-22T17:00:00Z","days":{"2026-12-22":{"rows":[]}}}
        with patch.object(earnings, "_cache", None), patch.object(earnings, "_deadline", 0), \
                patch.object(earnings, "urlopen") as fetch:
            fetch.return_value.__enter__.return_value.read.return_value=json.dumps(sample)
            self.assertEqual(earnings.snapshot(), sample)
            earnings._deadline=0
            fetch.side_effect=OSError()
            self.assertTrue(earnings.snapshot()["fallback"])
