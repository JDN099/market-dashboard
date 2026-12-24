"""Fetch only just-released series. Shared by Flask and the scheduled publisher."""
import json
import re
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor, wait
from threading import Lock
from time import monotonic

from scripts.figures import SERIES, format_value
from scripts.official_figures import plain, update, fred_values
from scripts.weekly import claims, crude

SOURCES = {
    "DOL": "https://www.dol.gov/newsroom/releases/ETA",
    "EIA": "https://www.eia.gov/petroleum/supply/weekly/",
    "BEA": "https://www.bea.gov/news/current-releases",
    "FRED": "https://fred.stlouisfed.org/",
    "Federal Reserve": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
    "BLS": "https://www.bls.gov/news.release/",
    "Economy Facts": "https://economyfacts.us/calendar",
}
EXTRA = {"Crude Oil Inventories", "New Home Sales", "Durable Goods Orders", "Core Durable Goods Orders"}
BLS = {"cpi":"cpi", "jobs":"empsit", "ppi":"ppi"}
_pool = ThreadPoolExecutor(max_workers=6)
_lock = Lock()
_cache = {}
_inflight = {}


def download(url):
    req = Request(url, headers={"User-Agent":"MarketV/1.3 (+https://github.com/JDN099/market-dashboard/issues)"})
    with urlopen(req, timeout=2.5) as response:
        return response.read(3000000).decode("utf-8-sig")


def bls_values(body, dt):
    text = plain(body)
    stamp = re.search(r"8:30 a\.m\. \(ET\) \w+, (\w+ \d+, \d{4})", text, re.I)
    if not stamp or datetime.strptime(stamp[1], "%B %d, %Y").date() != dt.date():
        return {}
    text = text[stamp.end():stamp.end()+2500]
    out = {}
    for name, prefix in {
        "Consumer Price Index":r"Consumer Price Index for All Urban Consumers \(CPI-U\)",
        "Core CPI":"index for all items less food and energy",
        "CPI Year over Year":"Over the last 12 months, the all items index",
        "Producer Price Index":"Producer Price Index for final demand",
    }.items():
        m = re.search(prefix+r" (rose|increased|advanced|fell|decreased|declined|moved down|moved up) (\d+\.\d+) percent", text, re.I)
        if m:
            out[name] = ("-" if m[1].lower() in ("fell","decreased","declined","moved down") else "") + m[2]+"%"
    jobs = re.search(r"Total nonfarm payroll employment (increased|rose|declined|fell|decreased) by ([\d,]+)", text, re.I)
    flat = re.search(r"Total nonfarm payroll employment [^.;]{1,80}?\(([+-]?[\d,]+)\)", text, re.I)
    if jobs or flat:
        n = int((jobs[2] if jobs else flat[1]).replace(",", ""))
        if jobs and jobs[1].lower() in ("declined", "fell", "decreased"):
            n = -n
        out["Employment Situation"] = f"{n/1000:g}K"
    rate = re.search(r"unemployment rate [^.;]{0,55}?(?:at|to|was) (\d+\.\d+) percent", text, re.I)
    if rate:
        out["Unemployment Rate"] = rate[1]+"%"
    return out


def group(name):
    if name in ("Initial Jobless Claims", "Crude Oil Inventories", "FOMC Rate Decision"):
        return name
    if name in EXTRA:
        return "fred"
    return SERIES[name][0]


def lookup(kind, dt, names, get):
    day = dt.date()
    if kind == "Crude Oil Inventories":
        week = day - timedelta(days=(day.weekday()-4)%7)
        stocks = crude(get)
        a, b = stocks[week.isoformat()], stocks[(week-timedelta(days=7)).isoformat()]
        if 100000 < min(a,b) <= max(a,b) < 1000000:
            return {kind: (f"{(a-b)/1000:.3f}M", "EIA")}
        return {}
    if kind == "Initial Jobless Claims":
        return {kind: claims(day, day-timedelta(days=(day.weekday()-5)%7), get, pdf=False)}
    if kind == "FOMC Rate Decision":
        url = day.strftime("https://www.federalreserve.gov/newsevents/pressreleases/monetary%Y%m%da.htm")
        body = plain(get(url)).replace("–","-")
        m = re.search(r"target range for the federal funds rate (?:at|to) [\d /-]+ to ([\d /-]+) percent", body)
        if m and day.strftime("%B %d, %Y").replace(" 0"," ") in body.replace(" 0"," "):
            value = sum(Fraction(x) for x in m[1].replace("-", " ").split())
            if 0 <= value <= 30:
                return {kind: (f"{float(value):.2f}%", "Federal Reserve")}
        return {}
    found = {}
    if kind in ("pce", "gdp", "fred"):
        refs = {dt.strftime("%Y-%m-%dT%H:%M|")+n:{} for n in names}
        month = {"macro":refs}
        (fred_values if kind == "fred" else update)({"due":month}, dt, get)
        for ref, metrics in month.get("figures", {}).items():
            if metrics.get("actual"):
                found[ref.split("|",1)[1]] = (metrics["actual"], metrics["origin"])
        if kind == "fred":
            return found
    if kind in BLS:
        try:
            values = bls_values(get(f"https://www.bls.gov/news.release/{BLS[kind]}.nr0.htm"), dt)
            found.update({n:(v,"BLS") for n,v in values.items() if n in names})
        except (OSError, ValueError):
            pass
    if len(found) < len(names):
        try:
            data = json.loads(get(f"https://economyfacts.us/api/v1/releases/{kind}.json"))
            if data["slug"] == kind:
                for report in data["reports"]:
                    if report["releaseDate"] == day.isoformat():
                        for name in names:
                            _, key, _, _, unit = SERIES[name]
                            value = format_value(report["firstPublished"].get(key), unit)
                            if value:
                                found.setdefault(name, (value, "Economy Facts"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return found


def collect(due, now, get=download, timeout=4):
    groups = {}
    for dt, name in due:
        if name in SERIES or name in EXTRA:
            if dt <= now < dt + timedelta(hours=1):
                groups.setdefault((dt, group(name)), set()).add(name)
    jobs = {}
    results = {}
    with _lock:
        for key in list(_cache):
            if _cache[key][0] <= monotonic():
                del _cache[key]
        for (dt, kind), names in groups.items():
            for name in list(names):
                if (dt,name) in _cache:
                    value = _cache[(dt,name)][1]
                    if value:
                        results[(dt,name)] = value
                    names.remove(name)
            if names:
                key = dt, kind, tuple(sorted(names))
                if key not in _inflight:
                    _inflight[key] = _pool.submit(lookup, kind, dt, key[2], get)
                jobs[key] = _inflight[key]
        for key in list(_inflight):
            if _inflight[key].done() and key[0] < now-timedelta(hours=1):
                del _inflight[key]
    if jobs:
        done, _ = wait(jobs.values(), timeout=timeout)
        for (dt, kind, names), job in jobs.items():
            if job not in done:
                continue
            try:
                values = job.result()
            except Exception as exc:
                print("Release source unavailable", kind, type(exc).__name__)
                values = {}
            with _lock:
                _inflight.pop((dt,kind,names), None)
                for name in names:
                    value = values.get(name)
                    _cache[(dt,name)] = (monotonic() + (3600 if value else 40), value)
                    if value:
                        results[(dt,name)] = value
    return results


def publish(path, now):
    data = json.loads(path.read_text())
    due = {}
    for month in data.values():
        refs = [s+"|"+n for s,n in month["rows"]] + list(month.get("macro", {}))
        for ref in refs:
            s, name = ref.split("|",1)
            if not month.get("figures", {}).get(ref, {}).get("actual"):
                due[(datetime.fromisoformat(s).replace(tzinfo=timezone.utc), name)] = month, ref
    updates = collect(due, now, timeout=20)
    for key, (value, origin) in updates.items():
        month, ref = due[key]
        month.setdefault("figures", {}).setdefault(ref, {}).update(actual=value, origin=origin, actual_updated=now.isoformat())
    if updates:
        path.write_text(json.dumps(data, indent=2, sort_keys=True)+"\n")
    print("Release window updates", len(updates))


if __name__ == "__main__":
    publish(Path("calendar.json"), datetime.now(timezone.utc))
