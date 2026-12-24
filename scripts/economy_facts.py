"""BLS subset of the Economy Facts calendar, normalized to MarketV names and UTC."""
import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

URL = "https://economyfacts.us/data/economic-calendar.json"
CREDIT = ("BLS calendar via Economy Facts (https://economyfacts.us/calendar), "
          "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/; filtered and normalized. "
          "BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov.")
NAMES = {"Jobs report": "Employment Situation", "CPI report": "Consumer Price Index",
         "PPI report": "Producer Price Index", "JOLTS": "Job Openings and Labor Turnover Survey",
         "JOLTS report": "Job Openings and Labor Turnover Survey",
         "Business Employment Dynamics": "Quarterly Data Series on Business Employment Dynamics",
         "Metropolitan Area Employment and Unemployment": "Metropolitan Area Employment and Unemployment (Monthly)",
         "State Employment and Unemployment": "State Employment and Unemployment (Monthly)"}


def parse(payload, now):
    data = json.loads(payload)
    generated = datetime.fromisoformat(data["generatedAt"])
    if not -timedelta(hours=2) <= now - generated <= timedelta(days=21):
        raise ValueError("Calendar generation time outside freshness window")
    groups = {}
    for event in data["events"]:
        if event["agency"] != "bls" or event["status"] != "official" or event["allDay"]:
            continue
        dt = datetime.fromisoformat(event["startUtc"])
        if dt.tzinfo is None or dt.astimezone(ZoneInfo("America/New_York")).date().isoformat() != event["date"]:
            raise ValueError("Invalid release time")
        title = re.sub(r"\s+\([^()]*\d{4}[^()]*\)$", "", event["title"]).strip()
        if not title or len(title) > 180:
            raise ValueError("Invalid release name")
        utc = dt.astimezone(timezone.utc)
        groups.setdefault(utc.strftime("%Y/%m"), set()).add((utc.strftime("%Y-%m-%dT%H:%M"), NAMES.get(title, title)))
    return groups, generated.isoformat()
