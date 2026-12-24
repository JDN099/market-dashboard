"""Read BLS dates from the St. Louis Fed calendar."""
import re
import time
from datetime import datetime, timezone, timedelta
from html import unescape
from zoneinfo import ZoneInfo


def read_fred(download, now):
    groups = {}
    start = now.date().replace(day=1)
    end = (start + timedelta(days=125)).replace(day=1) - timedelta(days=1)
    for rid, name in [(10, "Consumer Price Index"), (50, "Employment Situation"),
                      (46, "Producer Price Index"), (192, "Job Openings and Labor Turnover Survey")]:
        time.sleep(2)
        try:
            html = download(f"https://fred.stlouisfed.org/releases/calendar?m=&ob=rd&od=asc&y=&rid={rid}&vs={start}&ve={end}")
        except OSError as exc:
            print("FRED", rid, exc)
            continue
        table = " ".join(unescape(re.sub("<[^>]*>", " ", html)).split())
        matches = re.findall(r"([A-Z][a-z]+ \d{1,2}, \d{4})[^,]{0,90}?(\d{1,2}:\d\d [ap]m)\s+" + re.escape(name), table, re.I)
        print("FRED", rid, len(matches), "dates")
        if rid == 10 or not matches:
            i = max(0, table.find("Sort By"))
            print("Calendar format:", table[i:i+650])
        for day, hour in matches:
            local = datetime.strptime(day+" "+hour, "%B %d, %Y %I:%M %p").replace(tzinfo=ZoneInfo("America/Chicago"))
            if start <= local.date() <= end:
                stamp = local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M")
                groups.setdefault(local.strftime("%Y/%m"), set()).add((stamp, name))
    return groups
