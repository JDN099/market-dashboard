"""Build a rolling public schedule without database credentials."""
import json
import time
import re
from datetime import datetime, timezone, timedelta
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

HEADERS = {"User-Agent": "MarketV/1.1 (+https://github.com/JDN099/market-dashboard/issues)", "Accept": "text/html,text/calendar,*/*"}
URL = "https://www.bls.gov/schedule/{month}_sched_list.htm"


def collect(month):
    request = Request(URL.format(month=month), headers=HEADERS)
    with urlopen(request, timeout=12) as response:
        html = response.read(1500000).decode("utf-8")
    rows = []
    for row in re.findall(r'<tr class="release-list-[^"]+">(.*?)</tr>', html, re.S):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
        day, hour, _ = [unescape(re.sub('<[^>]+>', '', cell)).strip() for cell in cells]
        if not hour:
            continue
        title = re.search(r'<strong>(.*?)</strong>', cells[2], re.S)
        dt = datetime.strptime(day + ' ' + hour, '%A, %B %d, %Y %I:%M %p')
        if dt.strftime('%Y/%m') != month or not title:
            raise ValueError("Invalid release")
        utc = dt.replace(tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
        rows.append((utc.strftime('%Y-%m-%dT%H:%M'), unescape(title[1]).strip()))
    if not rows or '</html>' not in html.lower():
        raise ValueError("Incomplete schedule")
    return rows


def main():
    path = Path("calendar.json")
    old = json.loads(path.read_text()) if path.exists() else {}
    now = datetime.now(timezone.utc)
    day = now.date().replace(day=1) - timedelta(days=1)
    result = {}
    fresh = 0
    for index in range(5):
        if index:
            time.sleep(2)
        month = day.strftime('%Y/%m')
        day = (day.replace(day=1) + timedelta(days=32)).replace(day=1)
        try:
            rows = collect(month)
        except (OSError, ValueError) as exc:
            print(month, type(exc).__name__, str(exc))
            if month in old:
                result[month] = old[month]
        else:
            print(month, len(rows))
            result[month] = {"checked": now.isoformat(), "rows": rows}
            fresh += 1
    if not fresh:
        time.sleep(2)
        with urlopen(Request("https://www.bls.gov/schedule/news_release/bls.ics", headers=HEADERS), timeout=15) as response:
            feed = response.read().decode("utf-8-sig")
        if not feed.strip().endswith("END:VCALENDAR"):
            raise ValueError("Incomplete feed")
        groups = {}
        for event in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", re.sub(r"\r?\n[ \t]", "", feed), re.S):
            dt = re.search(r"DTSTART;TZID=US-Eastern:(\d+T\d+)", event)
            title = re.search(r"SUMMARY:([^\r\n]+)", event)
            if not dt or not title:
                raise ValueError("Unexpected event format")
            local = datetime.strptime(dt[1], "%Y%m%dT%H%M%S").replace(tzinfo=ZoneInfo("America/New_York"))
            stamp = local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M")
            groups.setdefault(local.strftime("%Y/%m"), []).append((stamp, title[1].replace(r"\,", ",")))
        for key, rows in groups.items():
            if key >= now.strftime("%Y/%m"):
                result[key] = {"checked": now.isoformat(), "rows": rows}
                fresh += 1
    if not fresh:
        raise SystemExit("No BLS months refreshed")
    path.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
