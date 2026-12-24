"""Read the Actions snapshot without requiring database credentials."""
import json
from dataclasses import replace
from scripts.release_window import collect, SOURCES
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from time import time
from urllib.request import urlopen

from .models import CalendarEvent, CalendarResult
from .providers.bls import BLS_SOURCE, BLS_SCHEDULE_URL, classify_bls_impact
from .service import CalendarService

URL = "https://raw.githubusercontent.com/JDN099/market-dashboard/calendar-data/calendar.json"


@lru_cache(maxsize=4)
def download(interval, fast=False):
    url = f"{URL}?window={interval}" if fast else URL
    with urlopen(url, timeout=3) as response:
        return json.loads(response.read(500000))


def read(data, start, end, countries, importances, now):
    events = []
    checked = now
    partial = False
    attempts = []
    def uncertain(metrics, stamp, incomplete=False):
        confirmed = metrics.get("schedule_confirmed")
        if confirmed and timedelta(0) <= now - datetime.fromisoformat(confirmed) <= timedelta(hours=36):
            return False
        return incomplete or not timedelta(0) <= now - stamp <= timedelta(hours=36)
    day = start.replace(day=1)
    while day <= end:
        key = day.strftime("%Y/%m")
        entry = data[key]
        attempts.append(datetime.fromisoformat(entry.get("refresh_attempt", entry["checked"])))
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
                    source=metrics.get("origin") or ("BLS via FRED" if fed else ("BLS via Economy Facts" if facts else BLS_SOURCE)),
                    source_url=SOURCES.get(metrics.get("origin")) or ("https://fred.stlouisfed.org/releases/calendar" if fed else ("https://economyfacts.us/calendar" if facts else BLS_SCHEDULE_URL)),
                    reporting_period=detail or None, actual=metrics.get("actual") if dt <= now else None,
                    actual_updated=metrics.get("actual_updated"),
                    timing_uncertain=uncertain(metrics, stamp, bool(entry.get("partial") or entry.get("source") == "FRED") and name not in titles),
                    forecast=metrics.get("forecast"), previous=metrics.get("previous"),
                ))
        for ref, info in entry.get("macro", {}).items():
            value, name = ref.split("|", 1)
            dt = datetime.strptime(value, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
            if not (start <= dt.date() <= end and "US" in countries and info["impact"] in importances):
                continue
            metrics = entry.get("figures", {}).get(ref, {})
            detail = " · ".join(filter(None, [metrics.get("measure"), metrics.get("period"), info.get("note")]))
            source = metrics.get("origin", info["source"])
            urls = {
                "BLS": BLS_SCHEDULE_URL,
                "Forex Factory": "https://www.forexfactory.com/calendar",
                "Federal Reserve": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
                "BEA": "https://www.bea.gov/news/current-releases",
                "DOL": "https://www.dol.gov/newsroom/releases/ETA",
                "FRED": "https://fred.stlouisfed.org/",
                "EIA": "https://www.eia.gov/petroleum/supply/weekly/",
            }
            macro_stamp = stamp
            if "Economy Facts" in info["source"]:
                macro_stamp = datetime.fromisoformat(entry.get("macro_generated", entry.get("generated", entry["checked"])))
            events.append(CalendarEvent(
                actual_updated=metrics.get("actual_updated"),
                timing_uncertain=uncertain(metrics, macro_stamp,
                    bool(info.get("note", "").startswith(("Estimated", "Tentative"))) or info["source"] == "Forex Factory"),
                id=f"macro-{value}-{name}", name=name, provider=source.lower().replace(" ", ""),
                scheduled_at=dt, importance=info["impact"], country="US", currency="USD",
                source=source, source_url=urls.get(source, "https://economyfacts.us/calendar"),
                reporting_period=detail or None, actual=metrics.get("actual") if dt <= now else None,
                forecast=metrics.get("forecast"), previous=metrics.get("previous"),
            ))
        day = (day + timedelta(days=32)).replace(day=1)
    events.sort(key=lambda e: (e.scheduled_at, {"high":0,"medium":1,"low":2}[e.importance]))
    stale = partial or now - checked > timedelta(hours=36) or any(e.timing_uncertain and e.actual is None for e in events)
    warning = ("Only selected releases were verified. Other release dates may have changed."
               if partial else "The schedule may be outdated. Figures refresh separately.")
    return CalendarResult(events, sorted({e.provider for e in events} or {"bls"}), checked, stale, warning if stale else None, min(attempts, default=None), partial)


class PublishedCalendar(CalendarService):
    def get_events(self, start_date, end_date, countries, importances):
        try:
            now = self.now()
            snapshot = download(int(time() // 900))
            result = read(snapshot, start_date, end_date, countries, importances, now)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
            return super().get_events(start_date, end_date, countries, importances)
        pending = [(e.scheduled_at, e.name) for e in result.events
                   if e.actual is None and e.scheduled_at <= now < e.scheduled_at + timedelta(hours=1)]
        if not pending:
            return result
        # During release windows, also pick up the latest scheduled publication.
        try:
            recent = download(int(time() // 60), fast=True)
            result = read(recent, start_date, end_date, countries, importances, now)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
            pass
        updates = collect([(e.scheduled_at, e.name) for e in result.events if e.actual is None], now)
        events = []
        for event in result.events:
            pair = updates.get((event.scheduled_at, event.name))
            if pair:
                value, source = pair
                event = replace(event, actual=value, actual_updated=None, source=source, source_url=SOURCES[source])
            events.append(event)
        return replace(result, events=events)
