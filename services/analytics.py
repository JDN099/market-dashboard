"""Private first-party daily counts. Never record URL parameters or request bodies."""
from datetime import datetime
import hashlib
import os
import threading
from zoneinfo import ZoneInfo

import psycopg2
from flask import request

PAGES = frozenset(("markets","watchlist","economic-calendar","earnings","sentiment","news"))
FEATURES = frozenset(("instrument.select","ticker.search","watchlist.sort","watchlist.add","watchlist.remove",
                     "calendar.date","calendar.impact","calendar.source","earnings.week","earnings.day",
                     "earnings.search","earnings.session","earnings.results","sentiment.method",
                     "news.range","news.more","news.article","chart.1D","chart.5D","chart.1M","chart.3M","chart.1Y"))
ROUTES = frozenset(("/quote","/api/quotes","/api/history","/api/history/batch","/api/economic-calendar",
                    "/api/earnings","/api/sentiment","/search","/news","/watchlist","/watchlist/add","/watchlist/remove"))
ZONE = ZoneInfo("America/Toronto")
_lock = threading.Lock()
_conn = None
_count = """INSERT INTO marketv_counts(day,kind,label) VALUES (%s,%s,%s)
            ON CONFLICT(day,kind,label) DO UPDATE SET hits=marketv_counts.hits+1"""


def allowed():
    if request.cookies.get("marketv_no_metrics") == "1":
        return False
    agent = request.user_agent.string.lower()
    return (request.headers.get("DNT") != "1" and request.headers.get("Sec-GPC") != "1"
            and not any(token in agent for token in ("bot","crawler","spider","preview","headless")))


def write(sql, params):
    global _conn
    url = os.getenv("DATABASE_URL")
    if not url or not _lock.acquire(timeout=0.15):
        return False
    try:
        if _conn is None or _conn.closed:
            _conn = psycopg2.connect(url, connect_timeout=2, sslmode="require")
            _conn.autocommit = True
        with _conn.cursor() as cur:
            cur.execute(sql, params)
        return True
    except psycopg2.Error:
        if _conn is not None:
            _conn.close()
        _conn = None
        return False
    finally:
        _lock.release()


def record_event(label, visitor):
    day = datetime.now(ZONE).date()
    if label in FEATURES:
        return write(_count,(day,"feature",label))
    if label not in PAGES:
        return False
    digest = hashlib.sha256((day.isoformat()+":"+visitor).encode()).digest()
    return write("""
        WITH purge AS (DELETE FROM marketv_daily_ids WHERE day < %s),
        first_seen AS (
            INSERT INTO marketv_daily_ids VALUES (%s,%s)
            ON CONFLICT DO NOTHING RETURNING day
        ), daily AS (
            INSERT INTO marketv_counts(day,kind,label)
            SELECT day,'visitor','unique' FROM first_seen
            ON CONFLICT(day,kind,label) DO UPDATE SET hits=marketv_counts.hits+1
        )
        """ + _count,(day,day,digest,day,"page",label))


def record_api(path, status, elapsed):
    if path not in ROUTES or elapsed is None:
        return
    day = datetime.now(ZONE).date()
    write("""INSERT INTO marketv_timings AS m(day,route,status,total_ms,max_ms,slow)
             VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(day,route,status) DO UPDATE SET
             calls=m.calls+1, total_ms=m.total_ms+excluded.total_ms,
             max_ms=greatest(m.max_ms,excluded.max_ms), slow=m.slow+excluded.slow""",
          (day,path,status,elapsed,elapsed,int(elapsed>1000)))
    if 200 <= status < 300 and path in ("/watchlist/add","/watchlist/remove"):
        write(_count,(day,"feature",path[1:].replace("/",".")))
