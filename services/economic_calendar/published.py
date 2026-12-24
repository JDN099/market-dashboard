"""Read the Actions snapshot without requiring database credentials."""
import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from time import time
from urllib.request import urlopen

from .models import CalendarEvent, CalendarResult
from .providers.bls import BLS_SOURCE, BLS_SCHEDULE_URL, classify_bls_impact
from .service import CalendarService

URL = "https://raw.githubusercontent.com/JDN099/market-dashboard/calendar-data/calendar.json"


@lru_cache(maxsize=1)
def download(interval):
    with urlopen(URL, timeout=4) as response:
        return json.loads(response.read(500000))


def read(data, start, end, countries, importances, now):
    events = []
    checked = now
    partial = False
    day = start.replace(day=1)
    while day <= end:
        key = day.strftime("%Y/%m")
        entry = data[key]
        stamp = datetime.fromisoformat(entry["checked"])
        if entry.get("source") == "Economy Facts":
            stamp = min(stamp, datetime.fromisoformat(entry["generated"]))
        if stamp > now or not entry["rows"] or len(entry["rows"]) > 150:
            raise ValueError("Invalid calendar month")
        checked = min(checked, stamp)
        titles = entry.get("verified_titles", [])
        partial |= entry.get("source") == "FRED" or bool(entry.get("partial"))
        for i, (value, name) in enumerate(entry["rows"]):
            dt = datetime.strptime(value, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
            if dt.strftime("%Y/%m") != key or not isinstance(name, str) or not name.strip():
                raise ValueError("Invalid calendar release")
            impact = classify_bls_impact(name)
            if start <= dt.date() <= end and "US" in countries and impact in importances:
                fed = entry.get("source") == "FRED" and name in titles
                facts = entry.get("source") == "Economy Facts" and (not titles or name in titles)
                metrics = entry.get("figures", {}).get(value + "|" + name, {})
                detail = " · ".join(filter(None, [metrics.get("measure"), metrics.get("period")]))
                events.append(CalendarEvent(
                    id=f"bls-list-{value}-{i}", name=name, provider="bls", scheduled_at=dt,
                    importance=impact, country="US", currency="USD",
                    source="BLS via FRED" if fed else ("BLS via Economy Facts" if facts else BLS_SOURCE),
                    source_url="https://fred.stlouisfed.org/releases/calendar" if fed else ("https://economyfacts.us/calendar" if facts else BLS_SCHEDULE_URL),
                    reporting_period=detail or None, actual=metrics.get("actual") if dt <= now else None,
                    forecast=metrics.get("forecast"), previous=metrics.get("previous"),
                ))
        day = (day + timedelta(days=32)).replace(day=1)
    stale = partial or now - checked > timedelta(hours=36)
    warning = ("Only selected releases were verified. Other BLS dates may have changed."
               if partial else "Showing saved BLS dates. The schedule may have changed.")
    return CalendarResult(events, ["bls"], checked, stale, warning if stale else None)


class PublishedCalendar(CalendarService):
    def get_events(self, start_date, end_date, countries, importances):
        try:
            return read(download(int(time() // 900)), start_date, end_date,
                        countries, importances, self.now())
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
            return super().get_events(start_date, end_date, countries, importances)
