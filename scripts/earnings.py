"""Rolling US earnings calendar. Dates and sessions use New York time."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


def amount(raw):
    text = str(raw).strip().replace("$", "").replace(",", "")
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    if not re.fullmatch(r"[+-]?\d{1,16}(?:\.\d{1,8})?", text):
        return None
    return float(text)


def parse(payload, future=False):
    data = payload["data"]
    rows = data["rows"]
    if not isinstance(rows, list):
        raise ValueError("missing results")
    by_symbol = {}
    for item in rows:
        ticker = str(item.get("symbol") or "").upper()
        if not re.fullmatch(r"[A-Z0-9.\-]{1,12}", ticker):
            continue
        actual = None if future else amount(item.get("eps"))
        estimate = amount(item.get("epsForecast"))
        surprise = None
        if actual is not None and estimate not in (None, 0):
            a, e = Decimal(str(actual)), Decimal(str(estimate))
            surprise = float(round((a-e)*100/abs(e), 2))
        by_symbol[ticker] = dict(symbol=ticker, name=str(item.get("name") or ticker)[:140],
            session={"time-pre-market":"Before open", "time-after-hours":"After close"}.get(item.get("time"), "Unspecified"),
            estimate=estimate, actual=actual, surprise=surprise,
            prior=amount(item.get("lastYearEPS")), cap=amount(item.get("marketCap")) or 0,
            quarter=str(item.get("fiscalQuarterEnding") or "")[:24])
    if rows and not by_symbol:
        raise ValueError("invalid schema")
    return sorted(by_symbol.values(), key=lambda r: -r["cap"])


def fetch(day, future):
    url = "https://api.nasdaq.com/api/calendar/earnings?date=" + day
    req = Request(url, headers={"User-Agent": "MarketV/1.0 (+https://github.com/JDN099/market-dashboard)", "Accept": "application/json"})
    with urlopen(req, timeout=9) as response:
        payload = json.loads(response.read(4000000))
    return parse(payload, future)


def main():
    path = Path("earnings.json")
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo("America/New_York")).date()
    previous = json.loads(path.read_text())["days"] if path.exists() else {}
    monday = today - timedelta(days=today.weekday())
    days = {}
    success = 0
    for offset in range(-7, 28):
        date = monday + timedelta(days=offset)
        if date.weekday() >= 5:
            continue
        key = date.isoformat()
        saved = previous.get(key)
        if saved:
            days[key] = saved
            age = now - datetime.fromisoformat(saved["checked"])
            if abs((date-today).days) > 1 and age < timedelta(hours=20):
                continue
        try:
            rows = fetch(key, date > today)
            if not rows and saved and saved["rows"]:
                continue
            days[key] = {"checked": now.isoformat(), "rows": rows}
            print(key, len(rows), "reports")
            success += 1
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            print(key, type(exc).__name__, str(exc)[:100])
            if not success and offset >= -5:
                break
        finally:
            time.sleep(0.6)
    if not success or not any(x["rows"] for x in days.values()):
        raise SystemExit("No usable earnings refresh. Preserving previous publication.")
    path.write_text(json.dumps(dict(updated=now.isoformat(), days=days), separators=(",", ":")))


if __name__ == "__main__":
    main()
