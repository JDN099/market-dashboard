"""Match release figures by indicator AND release time, never by day alone."""
import json
import math
import re
from datetime import datetime, timedelta, timezone

FF = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
SERIES = {
    "Core CPI": ("cpi", "coreMom", "Core CPI m/m", "Monthly change", "%"),
    "CPI Year over Year": ("cpi", "headline", "CPI y/y", "Annual change", "%"),
    "Core PPI": ("ppi", "coreMom", "Core PPI m/m", "Monthly change", "%"),
    "Unemployment Rate": ("jobs", "unemployment", "Unemployment Rate", "Unemployment rate", "%"),
    "Core PCE Price Index": ("pce", "coreMom", "Core PCE Price Index m/m", "Monthly change", "%"),
    "Personal Income": ("pce", "income", "Personal Income m/m", "Monthly change", "%"),
    "Personal Spending": ("pce", "spending", "Personal Spending m/m", "Monthly change", "%"),
    "Real GDP": ("gdp", "growth", "GDP", "Annualized q/q", "%"),
    "Retail Sales": ("retail-sales", "mom", "Retail Sales m/m", "Monthly change", "%"),
    "Retail Sales Ex Autos": ("retail-sales", "exAutos", "Core Retail Sales m/m", "Monthly change", "%"),
    "Industrial Production": ("industrial-production", "mom", "Industrial Production m/m", "Monthly change", "%"),
    "Capacity Utilization": ("industrial-production", "capacity", "Capacity Utilization Rate", "Utilization", "%"),
    "Housing Starts": ("housing-starts", "starts", "Housing Starts", "Annual rate", "M"),
    "Building Permits": ("housing-starts", "permits", "Building Permits", "Annual rate", "M"),
    "Trade Balance": ("trade", "balance", "Trade Balance", "Goods and services", "B"),
    "Initial Jobless Claims": ("", "", "Unemployment Claims", "Weekly claims", "K"),
    "FOMC Rate Decision": ("", "", "Federal Funds Rate", "Upper bound", "%"),
    "Consumer Price Index": ("cpi", "mom", "CPI m/m", "CPI · monthly change", "%"),
    "Producer Price Index": ("ppi", "mom", "PPI m/m", "Final demand · monthly change", "%"),
    "Employment Situation": ("jobs", "payrolls", "Non-Farm Employment Change", "Nonfarm payroll change", "K"),
    "Job Openings and Labor Turnover Survey": ("jolts", "openings", "JOLTS Job Openings", "Job openings", "M"),
}


def format_value(value, unit):
    if type(value) not in (float, int) or not math.isfinite(value):
        return None
    if unit == "B":
        return f"{value / 1000:.1f}B"
    if unit == "M":
        return f"{value / 1000:.2f}M"
    if unit == "K":
        return f"{value:g}K"
    return f"{value:.1f}%"


def weekly(events):
    result = {}
    for event in events:
        if event.get("country") != "USD":
            continue
        dt = datetime.fromisoformat(event["date"])
        if dt.tzinfo is None:
            continue
        stamp = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M")
        result[(stamp, event["title"])] = event
    return result


def fetch(download, url, parse):
    try:
        return parse(json.loads(download(url)))
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        print("::warning::Figure feed unavailable", url, str(exc)[:120])
        return {}


def entries(month):
    return list(month["rows"]) + [ref.split("|", 1) for ref in month.get("macro", {})]


def enrich(result, old, now, download, events=None):
    ff = fetch(download, FF, weekly)
    if events is not None and now.weekday() >= 3:
        upcoming = fetch(download, FF.replace("thisweek", "nextweek"), weekly)
        ff = {**{k: v for k, v in upcoming.items() if k[0][:10] > now.date().isoformat()}, **ff}
    print("Calendar weekly USD rows", len(ff))
    if events is not None:
        from macro import add_macro
        add_macro(result, old, events, ff, now)
    cache = {"": {}}
    for name, (slug, key, title, label, unit) in SERIES.items():
        if slug not in cache:
            cache[slug] = fetch(download, f"https://economyfacts.us/api/v1/releases/{slug}.json",
                        lambda data: {r["releaseDate"]: r for r in data["reports"] if data["slug"] == slug})
        reports = cache[slug]
        periods = {r["period"]: r for r in reports.values()}
        print("Calendar reports", slug, len(reports))
        for month, entry in result.items():
            for stamp, event_name in entries(entry):
                if name != event_name:
                    continue
                ref = stamp + "|" + name
                metrics = dict(old.get(month, {}).get("figures", {}).get(ref, {}))
                metrics.update(entry.get("figures", {}).get(ref, {}))
                dt = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
                report = reports.get(stamp[:10]) if dt <= now else None
                if report:
                    value = format_value(report["firstPublished"].get(key), unit)
                    if value:
                        metrics["actual"] = value
                    if slug == "gdp":
                        prior = reports.get(max((d for d in reports if d < stamp[:10]), default=""), {})
                    else:
                        period = datetime.strptime(report["period"], "%Y-%m")
                        prior = periods.get((period - timedelta(days=1)).strftime("%Y-%m"), {})
                    previous = report.get("priorPeriodInSameRelease", {}).get(key)
                    if previous is None:
                        previous = prior.get("firstPublished", {}).get(key)
                    metrics["period"] = report["label"]
                else:
                    previous = None
                    if reports and dt > now:
                        # Only carry forward to the very next release for this series.
                        last = max(reports)
                        dates = [s for m in result.values() for s, n in entries(m) if n == name and s[:10] > last]
                        if dates and stamp == min(dates) and 0 < (dt.date() - datetime.fromisoformat(last).date()).days <= 45:
                            previous = reports[last]["firstPublished"].get(key)
                if format_value(previous, unit):
                    metrics["previous"] = format_value(previous, unit)
                match = ff.get((stamp, title), {})
                if slug == "gdp":
                    match = next((ff[(stamp, v)] for v in ("Advance GDP q/q", "Prelim GDP q/q", "Final GDP q/q")
                                  if (stamp, v) in ff), {})
                if match:
                    metrics["schedule_confirmed"] = now.isoformat()
                for field in ("previous", "forecast"):
                    raw = match.get(field)
                    if field == "previous" and metrics.get("origin") == "BEA":
                        continue
                    if isinstance(raw, str) and re.fullmatch(r"[+-]?\d+(?:\.\d+)?" + unit, raw):
                        if field == "forecast" and dt <= now and metrics.get("forecast"):
                            continue
                        metrics[field] = raw
                        metrics["weekly"] = True
                metrics["measure"] = label
                entry.setdefault("figures", {})[ref] = metrics
