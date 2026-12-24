"""Keyless, independently refreshed US market indicators."""
import csv
import json
import math
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

if __package__:
    from .earnings_sources import Table
else:
    from earnings_sources import Table


def get(url):
    req = Request(url, headers={"User-Agent": "MarketV/1.0 (+https://github.com/JDN099/market-dashboard)"})
    with urlopen(req, timeout=14) as response:
        return response.read(7000000).decode("utf-8-sig", "replace")


def tables(url):
    parser = Table()
    parser.feed(get(url))
    return [[" ".join(cell.split()) for cell in row] for row in parser.rows]


def pct(raw):
    text = raw.strip().replace("−", "-")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?%", text):
        return float(text[:-1])
    return None


def breadth():
    rows = tables("https://stockanalysis.com/list/sp-500-stocks/")
    if not any("% Change" in row for row in rows):
        raise ValueError("Unexpected breadth format")
    values = {r[1]:pct(r[5]) for r in rows if len(r)>=6 and r[0].rstrip(".").isdigit() and pct(r[5]) is not None}
    if not 450 <= len(values) <= 520:
        raise ValueError(f"Coverage: {len(values)} of {len(rows)} rows")
    up = sum(x>0 for x in values.values())
    down = sum(x<0 for x in values.values())
    return dict(up=up, down=down, flat=len(values)-up-down, total=len(values))


def sectors():
    rows = tables("https://stockanalysis.com/stocks/industry/sectors/")
    if not any("1D Change" in row for row in rows):
        raise ValueError("Unexpected sector format")
    values = {r[0]:pct(r[6]) for r in rows if len(r)==8 and pct(r[6]) is not None}
    if len(values) != 11:
        raise ValueError(f"Only {len(values)} sectors")
    return dict(values=values)


def series(key):
    if key=="VIX":
        try:
            content = get("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv")
            rows = [(datetime.strptime(r["DATE"], "%m/%d/%Y").date().isoformat(), float(r["CLOSE"]))
                    for r in csv.DictReader(content.splitlines()) if r.get("CLOSE")]
            if rows and max(rows)[0] >= (datetime.now(timezone.utc)-timedelta(days=5)).date().isoformat():
                return sorted(rows), "Cboe"
        except (OSError, KeyError, ValueError):
            pass
    code = "VIXCLS" if key=="VIX" else "SP500"
    content = get("https://fred.stlouisfed.org/graph/fredgraph.csv?id="+code)
    rows = [(r[0], float(r[1])) for r in csv.reader(content.splitlines())
            if len(r)==2 and re.fullmatch(r"\d{4}-\d\d-\d\d",r[0]) and r[1] not in ("",".")]
    return sorted(rows), "FRED"


def closes(key):
    rows, source = series(key)
    rows = rows[-21:]
    if len(rows)<21 or any(not math.isfinite(x) or x<=0 for _,x in rows):
        raise ValueError("Insufficient closing prices")
    last = rows[-1][1]
    return dict(date=rows[-1][0], close=last, source=source,
                change=round((last/rows[0][1]-1)*100,2), history=[x for _,x in rows])


def archive(publication, history):
    if not __package__:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from services.sentiment import summarize
    from zoneinfo import ZoneInfo
    stamp = datetime.fromisoformat(publication["updated"])
    score = summarize(publication, stamp)["score"]
    if score is not None:
        history[stamp.astimezone(ZoneInfo("America/New_York")).date().isoformat()] = score


def main():
    path = Path("sentiment.json")
    old = json.loads(path.read_text()) if path.exists() else {}
    now = datetime.now(timezone.utc)
    history = dict(old.get("history", {}))
    if old.get("updated") and old.get("indicators"):
        archive(old, history)
    data = old.get("indicators", {})
    success = 0
    for key, fn in (("breadth",breadth),("sectors",sectors),("vix",lambda:closes("VIX")),
                    ("momentum",lambda:closes("SP500"))):
        try:
            item = fn()
            if item.get("date","") < data.get(key,{}).get("date",""):
                raise ValueError("Older observation")
            data[key] = dict(item, checked=now.isoformat())
            success += 1
            print("Collected",key,item.get("date",""),item.get("total",""))
        except (OSError, KeyError, ValueError, TypeError, IndexError) as exc:
            print("::warning::",key,type(exc).__name__,str(exc)[:120])
    if not success:
        raise SystemExit("All sources unavailable. Retaining previous publication.")
    publication = dict(updated=now.isoformat(), indicators=data)
    archive(publication, history)
    publication["history"] = {d: history[d] for d in sorted(history)[-90:]}
    path.write_text(json.dumps(publication, allow_nan=False))


if __name__=="__main__":
    main()
