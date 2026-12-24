"""Supplement the BLS calendar with US market releases and policy events."""
from datetime import datetime, timezone
import re

KINDS = {
    "pce": ["Core PCE Price Index", "Personal Income", "Personal Spending"],
    "gdp": ["Real GDP"], "retail-sales": ["Retail Sales", "Retail Sales Ex Autos"],
    "housing-starts": ["Housing Starts", "Building Permits"],
    "industrial-production": ["Industrial Production", "Capacity Utilization"],
    "trade": ["Trade Balance"], "jobless-claims": ["Initial Jobless Claims"],
    "fomc": ["FOMC Rate Decision"], "fomc-decision": ["FOMC Rate Decision"],
    "fomc-minutes": ["FOMC Meeting Minutes"],
}
RELATED = {"Consumer Price Index": ["Core CPI", "CPI Year over Year"],
           "Producer Price Index": ["Core PPI"], "Employment Situation": ["Unemployment Rate"]}
WEEKLY = {
    "ISM Manufacturing PMI": "ISM Manufacturing PMI", "ISM Services PMI": "ISM Services PMI",
    "CB Consumer Confidence": "Consumer Confidence", "Crude Oil Inventories": "Crude Oil Inventories",
    "Prelim UoM Consumer Sentiment": "Michigan Consumer Sentiment (Preliminary)",
    "Flash Manufacturing PMI": "Flash Manufacturing PMI", "Flash Services PMI": "Flash Services PMI",
    "ADP Non-Farm Employment Change": "ADP Employment Change", "Durable Goods Orders m/m": "Durable Goods Orders",
    "Core Durable Goods Orders m/m": "Core Durable Goods Orders", "New Home Sales": "New Home Sales",
    "Existing Home Sales": "Existing Home Sales", "Richmond Manufacturing Index": "Richmond Manufacturing Index",
}
HIGH = {"Core PCE Price Index", "Real GDP", "Retail Sales", "Initial Jobless Claims", "FOMC Rate Decision",
        "FOMC Meeting Minutes", "Core CPI", "CPI Year over Year", "Unemployment Rate", "Core PPI",
        "ISM Manufacturing PMI", "ISM Services PMI", "ADP Employment Change"}


def add_macro(data, old, events, weekly, now):
    extra = {}
    claims = [s for s, title in weekly if title == "Unemployment Claims"]
    def add(stamp, name, source, impact="medium", note=""):
        month = stamp[:7].replace("-", "/")
        if month in data:
            extra.setdefault(month, {})[stamp + "|" + name] = {
                "source": source, "impact": "high" if name in HIGH else impact, "note": note}
    for month, entry in data.items():
        for ref, info in old.get(month, {}).get("macro", {}).items():
            if ref.split("|")[1].startswith(("Advance Report on Durable Goods", "New Residential Sales")):
                continue
            if ref.endswith("|Initial Jobless Claims"):
                if info["note"] == "Estimated date" and any(abs((datetime.fromisoformat(s)-datetime.fromisoformat(ref[:16])).days) <= 2 for s in claims):
                    continue
                if info["source"] == "Forex Factory":
                    claims.append(ref[:16])
            if not events or ref[:10] < now.date().isoformat() or info["source"] == "Forex Factory":
                extra.setdefault(month, {})[ref] = info
        for stamp, name in entry["rows"]:
            for related in RELATED.get(name, []):
                add(stamp, related, "BLS" if entry.get("source") == "BLS" else "BLS via Economy Facts")
    for e in events:
        kind = e.get("kind")
        if e.get("agency") == "bls" or e.get("allDay") or not e.get("startUtc"):
            continue
        if e.get("status") != "official" and kind != "jobless-claims":
            continue
        if kind not in KINDS and e.get("importance") not in ("headline", "major"):
            continue
        stamp = datetime.fromisoformat(e["startUtc"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M")
        if kind == "jobless-claims" and any(abs((datetime.fromisoformat(s)-datetime.fromisoformat(stamp)).days) <= 2 for s in claims):
            continue
        names = KINDS.get(kind, [e["title"]])
        if e["title"].startswith("Advance Report on Durable Goods"):
            names = ["Durable Goods Orders", "Core Durable Goods Orders"]
        elif e["title"].startswith("New Residential Sales"):
            names = ["New Home Sales"]
        for name in names:
            note = "Estimated date" if e.get("status") == "computed" else ""
            if kind == "gdp":
                note = e["title"]
            add(stamp, name, "Economy Facts", "high" if e["importance"] == "headline" else "medium", note)
    # Announced meeting dates, tentative until confirmed by the Fed.
    # https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
    from zoneinfo import ZoneInfo
    for month, day in [(1,27), (3,17), (4,28), (6,9), (7,28), (9,15), (10,27), (11,17)]:
        key = f"2027/{month:02d}"
        if not any(ref.endswith("|FOMC Rate Decision") for ref in extra.get(key, {})):
            meeting = datetime(2027, month, day, 14, tzinfo=ZoneInfo("America/New_York"))
            add(meeting.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M"),
                "FOMC Rate Decision", "Federal Reserve", note="Tentative · expected time")
    for stamp in claims:
        add(stamp, "Initial Jobless Claims", "Forex Factory")
    for (stamp, title), row in weekly.items():
        if title not in WEEKLY:
            continue
        name = WEEKLY[title]
        month = stamp[:7].replace("-", "/")
        if month not in data:
            continue
        if stamp+"|"+name not in extra.get(month, {}):
            add(stamp, name, "Forex Factory", "high" if row["impact"] == "High" else "medium")
        data[month].setdefault("figures", {})[stamp+"|"+name] = {
            k: v for k in ("previous", "forecast") if isinstance((v := row.get(k)), str)
            and re.fullmatch(r"[+-]?\d+(?:\.\d+)?[KMB%]?", v)}
    for month, entry in data.items():
        entry["macro"] = extra.get(month, {})
        for ref in entry["macro"]:
            stamp, name = ref.split("|", 1)
            if any(s == stamp and WEEKLY.get(t) == name for s, t in weekly):
                entry.setdefault("figures", {}).setdefault(ref, {})["schedule_confirmed"] = now.isoformat()
            if ref in old.get(month, {}).get("figures", {}):
                figures = entry.setdefault("figures", {})
                figures[ref] = {**old[month]["figures"][ref], **figures.get(ref, {})}
    print("Calendar additional releases", sum(map(len, extra.values())))
