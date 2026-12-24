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
    def add(stamp, name, source, impact="medium", note=""):
        month = stamp[:7].replace("-", "/")
        if month in data:
            extra.setdefault(month, {})[stamp + "|" + name] = {
                "source": source, "impact": "high" if name in HIGH else impact, "note": note}
    for month, entry in data.items():
        for ref, info in old.get(month, {}).get("macro", {}).items():
            if not events or ref[:10] < now.date().isoformat() or info["source"] == "Forex Factory":
                extra.setdefault(month, {})[ref] = info
        for stamp, name in entry["rows"]:
            for related in RELATED.get(name, []):
                add(stamp, related, "BLS via Economy Facts")
    for e in events:
        kind = e.get("kind")
        if e.get("agency") == "bls" or e.get("allDay") or not e.get("startUtc"):
            continue
        if e.get("status") != "official" and kind != "jobless-claims":
            continue
        if kind not in KINDS and e.get("importance") not in ("headline", "major"):
            continue
        stamp = datetime.fromisoformat(e["startUtc"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M")
        names = KINDS.get(kind, [e["title"]])
        for name in names:
            note = "Estimated date" if e.get("status") == "computed" else ""
            if kind == "gdp":
                note = e["title"]
            add(stamp, name, "Economy Facts", "high" if e["importance"] == "headline" else "medium", note)
    for (stamp, title), row in weekly.items():
        if title not in WEEKLY:
            continue
        name = WEEKLY[title]
        month = stamp[:7].replace("-", "/")
        if month not in data:
            continue
        if any(ref.startswith(stamp[:10]) and ref.split("|")[1].startswith(name) and info["source"] != "Forex Factory"
               for ref, info in extra.get(month, {}).items()):
            continue
        add(stamp, name, "Forex Factory", "high" if row["impact"] == "High" else "medium")
        data[month].setdefault("figures", {})[stamp+"|"+name] = {
            k: v for k in ("previous", "forecast") if isinstance((v := row.get(k)), str)
            and re.fullmatch(r"[+-]?\d+(?:\.\d+)?[KMB%]?", v)}
    for month, entry in data.items():
        entry["macro"] = extra.get(month, {})
        for ref in entry["macro"]:
            if ref in old.get(month, {}).get("figures", {}):
                entry.setdefault("figures", {}).setdefault(ref, old[month]["figures"][ref])
    print("Calendar additional releases", sum(map(len, extra.values())))
