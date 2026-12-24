"""Supplement delayed report feeds with dated government releases."""
import re
from html import unescape

BEA = "https://www.bea.gov/news/current-releases"
DOL = "https://www.dol.gov/newsroom/releases/ETA"


def plain(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).replace("−", "-").split())


def update(data, now, download):
    from datetime import datetime, timezone
    pending = {}
    for m in data.values():
        for ref, info in m.get("macro", {}).items():
            stamp, name = ref.split("|", 1)
            dt = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
            if name not in ("Core PCE Price Index", "Personal Income", "Personal Spending", "Real GDP", "Initial Jobless Claims"):
                continue
            if dt <= now and (now - dt).days < 10:
                metrics = m.setdefault("figures", {}).setdefault(ref, {})
                if not metrics.get("actual"):
                    pending[name] = (dt.strftime("%B %d, %Y").replace(" 0", " "), metrics)
    if "Initial Jobless Claims" in pending:
        day, metrics = pending.pop("Initial Jobless Claims")
        try:
            body = plain(download(DOL))
            match = re.search(re.escape(day) + r" Unemployment Insurance Weekly Claims Report .{0,160}?initial claims was ([\d,]+)", body, re.I)
            if match:
                metrics.update(actual=f"{int(match[1].replace(',', '')) / 1000:g}K", origin="DOL")
        except (OSError, ValueError) as exc:
            print("Calendar DOL unavailable", str(exc)[:90])
    if not pending:
        return
    try:
        index = download(BEA)
        links = re.findall(r'href="(?:https://www.bea.gov)?(/news/\d{4}/(?:personal-income-and-outlays-|gdp-)[a-z0-9-]+)"', index)
        for link in list(dict.fromkeys(links))[:3]:
            body = plain(download("https://www.bea.gov" + link))
            for name, (day, metrics) in pending.items():
                if not re.search(r"EMBARGOED UNTIL RELEASE AT .{0,60}" + re.escape(day), body, re.I):
                    continue
                if name == "Real GDP" and "/gdp-" in link:
                    match = re.search(r"Real gross domestic product \(GDP\) (increased|decreased) at an annual rate of ([\d.]+) percent", body, re.I)
                    if match:
                        metrics.update(actual=("-" if match[1].lower()=="decreased" else "") + match[2]+"%", origin="BEA")
                elif name != "Real GDP" and "/personal-income-" in link:
                    label = {"Personal Income":"Current-dollar personal income","Personal Spending":"Current-dollar PCE",
                             "Core PCE Price Index":"PCE price index excluding food and energy"}[name]
                    match = re.search(label + r" (-?\d+\.\d+) (-?\d+\.\d+)", body, re.I)
                    if match:
                        metrics.update(actual=match[2]+"%", previous=match[1]+"%", origin="BEA")
    except (OSError, ValueError) as exc:
        print("Calendar BEA unavailable", str(exc)[:90])


def fred_values(data, now, download):
    """Use dated observations only, keeping the first value we see for a release."""
    import csv
    from datetime import datetime, timedelta, timezone
    for name, series in [("Initial Jobless Claims", "ICSA"), ("New Home Sales", "HSN1F"),
                         ("Durable Goods Orders", "DGORDER"), ("Core Durable Goods Orders", "ADXTNO")]:
        pending = []
        for m in data.values():
            for ref, info in m.get("macro", {}).items():
                stamp, title = ref.split("|", 1)
                if title != name:
                    continue
                dt = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
                if not dt <= now < dt + timedelta(days=14):
                    continue
                metrics = m.setdefault("figures", {}).setdefault(ref, {})
                if not metrics.get("actual"):
                    pending.append((dt.date(), metrics, info))
        if not pending:
            continue
        try:
            csv_data = download("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + series)
            values = {r["observation_date"]: float(r[series]) for r in csv.DictReader(csv_data.splitlines())
                      if r[series] not in ("", ".")}
            print("Calendar FRED", series, max(values))
            for day, metrics, info in pending:
                if series == "ICSA":
                    obs = day - timedelta(days=(day.weekday() - 5) % 7)
                    prev = obs - timedelta(days=7)
                    unit = "K"
                    factor = 1000
                else:
                    obs = (day.replace(day=1) - timedelta(days=1)).replace(day=1)
                    prev = (obs - timedelta(days=1)).replace(day=1)
                    unit = "K"
                    factor = 1
                if obs.isoformat() not in values:
                    continue
                current = values[obs.isoformat()]
                previous = values.get(prev.isoformat())
                if series in ("DGORDER", "ADXTNO"):
                    if not previous:
                        continue
                    metrics["actual"] = f"{100*(current/previous-1):.1f}%"
                    metrics["measure"] = "Monthly change"
                else:
                    metrics["actual"] = f"{current/factor:g}{unit}"
                    if previous is not None:
                        metrics.setdefault("previous", f"{previous/factor:g}{unit}")
                metrics["origin"] = "FRED"
        except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
            print("Calendar FRED unavailable", series, str(exc)[:100])


def oil(data, now, download):
    """Weekly change in commercial crude stocks, excluding the strategic reserve."""
    import csv
    from datetime import datetime, timedelta, timezone
    for month in data.values():
        for ref in month.get("macro", {}):
            stamp, name = ref.split("|", 1)
            if name != "Crude Oil Inventories":
                continue
            dt = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
            metrics = month.setdefault("figures", {}).setdefault(ref, {})
            if not dt <= now < dt + timedelta(days=7) or metrics.get("actual"):
                continue
            try:
                raw = download("https://ir.eia.gov/wpsr/table1.csv")
                table = list(csv.reader(raw.splitlines()))
                week = dt.date() - timedelta(days=(dt.weekday() - 4) % 7)
                print("Calendar EIA", str(table[:2])[:350])
                for row in table:
                    if "WCESTUS1" not in str(row) and "excluding spr" not in str(row).lower():
                        continue
                    print("Calendar EIA stocks", str(row)[:300])
                    if not any(week.strftime(fmt) in raw[:900] for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d")):
                        continue
                    values = [float(v.replace(",", "")) for v in row if re.fullmatch(r"[0-9,]+(?:\.\d+)?", v.strip())]
                    if len(values) >= 2 and all(200000 < v < 800000 for v in values[:2]):
                        metrics.update(actual=f"{(values[0]-values[1])/1000:.1f}M", origin="EIA")
            except (OSError, ValueError, csv.Error) as exc:
                print("Calendar EIA unavailable", str(exc)[:90])
