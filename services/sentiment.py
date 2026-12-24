"""Read the last successful publication without using any market quote credits."""
import json
import time
from threading import Lock
from urllib.request import urlopen

URL = "https://raw.githubusercontent.com/JDN099/market-dashboard/sentiment-data/sentiment.json"
_cache = None
_deadline = 0
_lock = Lock()


def snapshot():
    global _cache, _deadline
    with _lock:
        now = time.monotonic()
        if _cache and now < _deadline:
            return _cache
        try:
            with urlopen(URL, timeout=6) as response:
                data = json.loads(response.read(100000))
            if not isinstance(data, dict) or not data.get("updated") or not isinstance(data.get("indicators"), dict) or not data["indicators"]:
                raise ValueError("Empty publication")
            _cache = data
            _deadline = now + 240
        except (OSError, ValueError, KeyError, TypeError):
            if not _cache:
                raise
            _deadline = now + 60
            return dict(_cache, fallback=True)
        return _cache


def summarize(data, now):
    """MarketV 0–100 risk appetite. Never impute missing indicators."""
    from datetime import datetime, timedelta
    indicators = {}
    scores = []
    for key, raw in data["indicators"].items():
        age = now - datetime.fromisoformat(raw["checked"])
        stale = age > timedelta(hours=36) or age < timedelta(0)
        if raw.get("date"):
            stale |= not 0 <= (now.date()-datetime.fromisoformat(raw["date"]).date()).days <= 5
        if key == "breadth":
            score = 100*(raw["up"] + raw["flat"]/2)/raw["total"]
        elif key == "sectors":
            changes = raw["values"].values()
            score = 100*sum(1 if x>0 else 0.5 if x==0 else 0 for x in changes)/len(changes)
        elif key == "vix":
            score = 100-5*(raw["close"]-10)
        elif key == "momentum":
            score = 50+5*raw["change"]
        else:
            continue
        score = round(max(0, min(100, score)), 1)
        indicators[key] = dict(raw, stale=stale, score=score)
        if not stale:
            scores.append(score)
    score = round(sum(scores)/4) if len(scores)==4 else None
    return dict(data, indicators=indicators, score=score)
