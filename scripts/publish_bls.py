"""Build a rolling public schedule without database credentials."""
import json
import time
import re
from datetime import datetime, timezone, timedelta
from html import unescape
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

HEADERS = {"User-Agent": "MarketV/1.1 (+https://github.com/JDN099/market-dashboard/issues)", "Accept": "text/html,text/calendar,*/*"}
URL = "https://www.bls.gov/schedule/{month}_sched_list.htm"


def download(url):
    # Use the runner's HTTP/2-capable curl and identify the project to BLS.
    response = subprocess.run([
        "curl", "--fail", "--silent", "--show-error", "--max-time", "20",
        "--max-filesize", "1500000", "--user-agent", HEADERS["User-Agent"],
        "--header", "Accept: " + HEADERS["Accept"], "--compressed", url,
    ], capture_output=True)
    if response.returncode:
        raise OSError(response.stderr.decode(errors="replace")[:200])
    return response.stdout.decode("utf-8-sig")


def collect(month):
    # Read the rendered public schedule with the runner's stock Chrome.
    page = subprocess.run([
        "google-chrome", "--headless", "--disable-background-networking",
        "--disable-extensions", "--dump-dom", URL.format(month=month)
    ], capture_output=True, timeout=25)
    html = page.stdout.decode("utf-8", errors="replace")
    if "access denied" in html.lower() or "ERR_" in html or page.returncode:
        raise OSError("403 or unavailable calendar page")
    html = html.replace("<tbody>", "").replace("</tbody>", "")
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
    denied = False
    for index in range(14):
        if index and not denied:
            time.sleep(2)
        month = day.strftime('%Y/%m')
        day = (day.replace(day=1) + timedelta(days=32)).replace(day=1)
        if denied:
            if month in old:
                result[month] = old[month]
            continue
        try:
            rows = collect(month)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            denied = "403" in str(exc) or isinstance(exc, subprocess.TimeoutExpired)
            print(month, type(exc).__name__, str(exc))
            if month in old:
                result[month] = old[month]
        else:
            print(month, len(rows))
            result[month] = {"checked": now.isoformat(), "rows": rows}
            fresh += 1
    if not fresh:
        time.sleep(2)
        try:
            if denied:
                raise OSError("BLS declined access")
            feed = download("https://www.bls.gov/schedule/news_release/bls.ics")
        except OSError:
            from fed_calendar import read_fred
            groups = read_fred(download, now)
            for key, rows in groups.items():
                print("Secondary dates", key, sorted(rows))
                if len({title for _, title in rows}) < 3:
                    continue
                previous = result.get(key, {})
                names = {title for _, title in rows}
                # A calendar can have two JOLTS releases in one month. Keep
                # unconfirmed dates if the secondary source has fewer rows.
                for title in names.copy():
                    if sum(r[1] == title for r in previous.get("rows", [])) > sum(r[1] == title for r in rows):
                        names.remove(title)
                rows = [r for r in rows if r[1] in names]
                if len(names) < 3:
                    continue
                retained = [row for row in previous.get("rows", []) if row[1] not in names]
                result[key] = {
                    "checked": now.isoformat(), "rows": sorted(retained + list(map(list, rows))),
                    "source": "FRED", "verified_titles": sorted(names),
                    "bls_checked": previous.get("bls_checked", previous.get("checked")),
                }
            if not any(entry["checked"] == now.isoformat() and key >= now.strftime("%Y/%m")
                       for key, entry in result.items()):
                raise SystemExit("Insufficient FRED coverage")
            path.write_text(json.dumps(result, indent=2) + "\n")
            return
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
