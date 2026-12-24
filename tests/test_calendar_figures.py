import json
import unittest
from datetime import datetime, timezone
from scripts.figures import enrich, FF, format_value


class FigureTests(unittest.TestCase):
    def test_time_and_series_match_and_persistence(self):
        stamp = '2027-04-13T12:30'
        name = 'Consumer Price Index'
        ref = stamp + '|' + name
        month = '2027/04'
        rows = [[stamp, name], [stamp, 'Real Earnings']]
        data = {month: {'rows': rows}}
        now = datetime(2027, 4, 12, tzinfo=timezone.utc)
        event = dict(country='USD', date='2027-04-13T08:30:00-04:00', title='CPI m/m', forecast='0.2%', previous='0.1%')
        def download(url):
            if url == FF:
                return json.dumps([event, dict(event, title='Core CPI m/m', forecast='2%'),
                                   dict(event, date='2027-04-13T09:30:00-04:00', forecast='3%')])
            return json.dumps({'slug':'cpi', 'reports': [
                dict(period='2027-03', label='March 2027', releaseDate='2027-04-13', firstPublished={'mom':0})]})
        enrich(data, {}, now, download)
        metrics = data[month]['figures'][ref]
        self.assertNotIn('actual', metrics)
        self.assertEqual(metrics['forecast'], '0.2%')
        self.assertEqual(metrics['previous'], '0.1%')
        self.assertEqual(len(data[month]['figures']), 1)
        updated = {month: {'rows': rows}}
        enrich(updated, data, now.replace(day=15), lambda url: '[]' if url == FF else download(url))
        self.assertEqual(updated[month]['figures'][ref]['actual'], '0.0%')
        self.assertEqual(updated[month]['figures'][ref]['forecast'], '0.2%')

    def test_units(self):
        self.assertEqual(format_value(-6, 'K'), '-6K')
        self.assertEqual(format_value(7739, 'M'), '7.74M')
        self.assertIsNone(format_value(None, '%'))

    def test_weekly_claims_holiday_and_duplicate_orders(self):
        from scripts.macro import add_macro
        data = {"2026/12": {"rows": []}}
        events = [dict(kind="jobless-claims", startUtc="2026-12-24T13:30:00Z",
                       status="computed", title="Claims", importance="headline"),
                  dict(kind="durable", startUtc="2026-12-23T13:30:00Z",
                       status="official", title="Advance Report on Durable Goods", importance="major")]
        ff = {("2026-12-23T13:30","Unemployment Claims"): {},
              ("2026-12-23T13:30","Durable Goods Orders m/m"): {"impact":"High","forecast":"-0.7%"}}
        add_macro(data, {}, events, ff, datetime(2026, 12, 23, tzinfo=timezone.utc))
        macro = data["2026/12"]["macro"]
        self.assertEqual(len(macro), 3)
        self.assertIn("2026-12-23T13:30|Initial Jobless Claims", macro)
        self.assertEqual(data["2026/12"]["figures"]["2026-12-23T13:30|Durable Goods Orders"]["forecast"], "-0.7%")

    def test_weekly_refresh_keeps_actual(self):
        from scripts.macro import add_macro
        ref = '2026-12-23T15:30|Crude Oil Inventories'
        old = {'2026/12': {'figures': {ref: {'actual': '0.828M', 'origin': 'EIA'}}}}
        data = {'2026/12': {'rows': []}}
        feed = {('2026-12-23T15:30','Crude Oil Inventories'): {'impact':'Low','forecast':'-0.9M'}}
        add_macro(data, old, [], feed, datetime(2026, 12, 23, tzinfo=timezone.utc))
        self.assertEqual(data['2026/12']['figures'][ref]['actual'], '0.828M')
