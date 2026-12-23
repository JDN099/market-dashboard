"""Read the independently refreshed BLS schedule, retaining last good months."""
import json
from datetime import datetime, timedelta, timezone
from urllib.request import urlopen

from services.shared_cache import shared_state

URL = "https://raw.githubusercontent.com/JDN099/market-dashboard/calendar-data/calendar.json"


def validate(data, now):
    result = {}
    for month, entry in data.items():
        try:
            checked = datetime.fromisoformat(entry["checked"])
            rows = entry["rows"]
            if checked > now or not rows or len(rows) > 150:
                continue
            for stamp, name in rows:
                date = datetime.strptime(stamp, "%Y-%m-%dT%H:%M")
                if date.strftime("%Y/%m") != month or not isinstance(name, str) or not name.strip():
                    raise ValueError
            result[month] = entry
        except (TypeError, ValueError, KeyError):
            continue
    return result


def read_schedule(now):
    with shared_state("bls-months") as state:
        months = state.setdefault("months", {})
        if now.timestamp() >= state.get("retry", 0):
            state.update(_dirty=True, retry=now.timestamp() + 600)
            try:
                with urlopen(URL, timeout=4) as response:
                    data = json.loads(response.read(500000))
                valid = validate(data, now) if isinstance(data, dict) else {}
                for key, entry in valid.items():
                    if key not in months or entry["checked"] > months[key]["checked"]:
                        months[key] = entry
                if valid:
                    state["retry"] = now.timestamp() + 1800
                    for key in sorted(months)[:-15]:
                        del months[key]
            except (OSError, ValueError):
                pass
        return months


def lookup(start, end, countries, importances):
    from services.economic_calendar.snapshot import render
    now = datetime.now(timezone.utc)
    try:
        months = read_schedule(now)
    except Exception:
        return None
    day = start.replace(day=1)
    rows = []
    checked = now
    while day <= end:
        entry = months.get(day.strftime("%Y/%m"))
        if not entry:
            return None
        checked = min(checked, datetime.fromisoformat(entry["checked"]))
        rows.extend(entry["rows"])
        day = (day + timedelta(days=32)).replace(day=1)
    if now - checked > timedelta(hours=36):
        return None
    return render(rows, checked, start, end, countries, importances)
