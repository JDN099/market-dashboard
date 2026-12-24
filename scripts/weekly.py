"""Independent weekly source checks. Read only exact, completed reporting weeks."""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode


def crude(download):
    query = urlencode({"api_key":"DEMO_KEY", "frequency":"weekly", "data[0]":"value",
                       "facets[series][]":"WCESTUS1", "sort[0][column]":"period",
                       "sort[0][direction]":"desc", "length":6})
    payload = json.loads(download("https://api.eia.gov/v2/petroleum/stoc/wstk/data/?" + query))
    records = payload["response"]["data"]
    return {row["period"]: int(row["value"]) for row in records
            if row["series"] == "WCESTUS1" and row["units"] == "MBBL" and row["process"] == "SAX" and row["duoarea"] == "NUS"}


def refresh(data, now, download):
    stocks = None
    for month in data.values():
        for ref in month.get("macro", {}):
            stamp, name = ref.split("|", 1)
            if name not in ("Initial Jobless Claims", "Crude Oil Inventories"):
                continue
            dt = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
            if not dt <= now < dt + timedelta(days=21):
                continue
            metrics = month.setdefault("figures", {}).setdefault(ref, {})
            if metrics.get("actual") and metrics.get("observed_week"):
                continue
            oil = name == "Crude Oil Inventories"
            week = dt.date() - timedelta(days=(dt.weekday() - (4 if oil else 5)) % 7)
            try:
                if oil:
                    if stocks is None:
                        stocks = crude(download)
                    current, prior = stocks[week.isoformat()], stocks[(week - timedelta(days=7)).isoformat()]
                    if not all(100000 < value < 1000000 for value in (current, prior)):
                        raise ValueError("Invalid commercial stocks")
                    actual, origin = f"{(current-prior)/1000:.3f}M", "EIA"
                else:
                    actual, origin = claims(dt.date(), week, download)
                metrics.update(actual=actual, origin=origin, observed_week=week.isoformat())
                print("Calendar verified", name, week, actual, origin)
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                print("Calendar waiting", name, week, type(exc).__name__)


def parse_claims(text, week):
    import re
    text = " ".join(text.split())
    match = re.search(r"week ending ([A-Za-z]+) (\d{1,2})(?:, (\d{4}))?,? the advance figure for seasonally adjusted initial claims was ([0-9,]+)", text, re.I)
    if not match or match[1].lower() != week.strftime("%B").lower() or int(match[2]) != week.day or (match[3] and int(match[3]) != week.year):
        raise ValueError("Missing or mismatched claim week")
    count = int(match[4].replace(",", ""))
    if not 10000 < count < 10000000:
        raise ValueError("Invalid claims count")
    return f"{count/1000:g}K", "DOL"


def claims(day, week, download, pdf=True):
    import io
    import re
    import subprocess
    import xml.etree.ElementTree as ET
    from html import unescape
    from email.utils import parsedate_to_datetime
    try:
        root = ET.fromstring(download("https://www.dol.gov/rss/releases.xml"))
        for item in root.findall(".//item"):
            if "weekly claims" not in item.findtext("title", "").lower():
                continue
            published = parsedate_to_datetime(item.findtext("pubDate", ""))
            if published.date() == day:
                return parse_claims(re.sub("<[^>]*>", " ", unescape(item.findtext("description", ""))), week)
    except (ET.ParseError, OSError, ValueError, TypeError):
        pass
    try:
        if not pdf:
            raise ValueError("Waiting for claims RSS")
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError("PDF reader unavailable") from exc
    for url in ("https://www.dol.gov/ui/data.pdf", day.strftime("https://oui.doleta.gov/press/%Y/%m%d%y.pdf")):
        try:
            response = subprocess.run(["curl", "--fail", "--silent", "--show-error", "--max-time", "15",
                                       "--max-filesize", "4000000", url], capture_output=True)
            if response.returncode or not response.stdout.startswith(b"%PDF"):
                print("Calendar report unavailable", url, response.stderr[:80])
                continue
            page = " ".join(PdfReader(io.BytesIO(response.stdout)).pages[0].extract_text().split())
            if re.search(day.strftime("%B ") + r"0?" + str(day.day) + day.strftime(", %Y"), page, re.I):
                return parse_claims(page, week)
        except Exception as exc:
            print("Calendar report skipped", type(exc).__name__)
    raise ValueError("No dated claims report")
