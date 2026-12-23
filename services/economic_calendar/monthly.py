"""Read the official monthly list when the iCalendar feed is unavailable."""
import re
from datetime import datetime, timezone
from html import unescape
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from services.economic_calendar.providers.bls import BLS_USER_AGENT

URL = "https://www.bls.gov/schedule/{month}_sched_list.htm"


def parse_month(html):
    rows = []
    for row in re.findall(r'<tr class="release-list-[^"]+">(.*?)</tr>', html, re.S):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
        if len(cells) != 3:
            continue
        day, hour, _ = [unescape(re.sub('<[^>]+>', '', cell)).strip() for cell in cells]
        if not hour:
            continue  # Holidays have no release time.
        title = re.search(r'<strong>(.*?)</strong>', cells[2], re.S)
        if not title:
            raise ValueError("Missing BLS title")
        dt = datetime.strptime(day + ' ' + hour, '%A, %B %d, %Y %I:%M %p')
        utc = dt.replace(tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
        rows.append((utc.strftime('%Y-%m-%dT%H:%M'), unescape(title[1]).strip()))
    if not rows:
        raise ValueError("Empty BLS schedule")
    return rows


def fetch_month(month):
    req = Request(URL.format(month=month), headers={"User-Agent": BLS_USER_AGENT})
    with urlopen(req, timeout=4) as response:
        return parse_month(response.read(1500000).decode("utf-8", errors="replace"))
