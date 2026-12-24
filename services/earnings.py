"""Read the last successful publication without using any market quote credits."""
import json
import time
from threading import Lock
from urllib.request import urlopen

URL = "https://raw.githubusercontent.com/JDN099/market-dashboard/earnings-data/earnings.json"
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
                data = json.loads(response.read(4000000))
            if not isinstance(data, dict) or not data.get("updated") or not isinstance(data.get("days"), dict) or not data["days"]:
                raise ValueError("Empty publication")
            _cache = data
            _deadline = now + 240
        except (OSError, ValueError, KeyError, TypeError):
            if not _cache:
                raise
            _deadline = now + 60
            return dict(_cache, fallback=True)
        return _cache
