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
