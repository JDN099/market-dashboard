"""Fallback headlines: use only timestamped, attributed links, not article bodies."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

FEEDS = (
    ("cnbc.com", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("cnbc.com", "https://www.cnbc.com/id/10001147/device/rss/rss.html"),
    ("cnbc.com", "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    ("marketwatch.com", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse"),
    ("federalreserve.gov", "https://www.federalreserve.gov/feeds/press_monetary.xml"),
    ("marketwatch.com", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("cnbc.com", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
)


def parse_items(payload, source):
    articles = []
    for item in ElementTree.fromstring(payload).findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        try:
            stamp = parsedate_to_datetime(item.findtext("pubDate") or "")
            url = urlparse(link)
            host = url.hostname or ""
            if not title or not stamp.tzinfo or url.scheme != "https":
                continue
            if host != source and not host.endswith("." + source):
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        articles.append(dict(title=title, url=link, source=source, symbols=[],
                             published_at=stamp.astimezone(timezone.utc).isoformat()))
    return articles


from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import re
import time

MARKETS = re.compile(
    r"\b(s&p ?500|nasdaq|dow jones|dow futures|dow (?:rises|falls|drops|jumps|gains)|"
    r"wall street|russell 2000|stock futures|stock market|(?:u[.]s[.] |us |global |tech )stocks|stocks (?:rise|fall|rally|sink|drop|climb|slide|jump|close|open|gain|retreat|rebound)|equities|treasur(?:y|ies)|"
    r"bond yields?|dollar index|euro|bitcoin|btc|crude|oil prices?|oil futures|brent|wti|gold prices?|gold futures|opec|"
    r"fed|fomc|federal reserve|powell|interest rates?|rate cuts?|rate hikes?|inflation|"
    r"cpi|ppi|pce|gdp|payrolls|jobs report|unemployment|jobless claims|retail sales|"
    r"consumer spending|consumer confidence|manufacturing pmi|ism|tariffs?|recession)\b", re.I)
COMPANY = re.compile(r"\b(nvidia|apple|microsoft|amazon|alphabet|google|meta|tesla|broadcom|jpmorgan|amd)\b", re.I)
CATALYST = re.compile(r"\b(earnings|profit|revenue|guidance|forecast|outlook|antitrust|shares|results|sales)\b", re.I)
NOISE = re.compile(r"\b(should (?:i|you)|to buy|best stocks|stocks to|top \d+|retire(?:ment)?|"
                   r"dividend stocks|millionaire|motley fool|sponsored|deals?|credit cards?|"
                   r"my (?:wife|husband)|how to|passive income|price prediction|personal finance|too cheap|stock picks|grocery stocks|my portfolio)\b", re.I)


MACRO = re.compile(
    r"\b(s&p ?500|nasdaq|dow jones|stock futures|fed|fomc|federal reserve|powell|"
    r"treasury yields?|treasuries|inflation|cpi|ppi|pce|gdp|jobs report|payrolls|"
    r"jobless claims|rate cuts?|rate hikes?|tariffs?|oil prices?|opec)\b", re.I)


def select(rows, now, hours):
    seen = set()
    result = []
    for row in sorted(rows, key=lambda item: item["published_at"], reverse=True):
        title = row["title"]
        key = re.sub(r"\W", "", title.lower())
        if not 0 <= now - datetime.fromisoformat(row["published_at"]).timestamp() <= hours * 3600:
            continue
        if NOISE.search(title) or not (MARKETS.search(title) or
                                       COMPANY.search(title) and CATALYST.search(title)):
            continue
        url = row["url"].split("?")[0]
        if key in seen or url in seen:
            continue
        seen.update((key, url))
        result.append(row)
    # Give macro headlines a six-hour boost without burying new developments.
    return sorted(result, key=lambda row: (
        datetime.fromisoformat(row["published_at"]).timestamp()
        + (21600 if MACRO.search(row["title"]) else 0)
    ), reverse=True)


def read_feed(pair):
    source, url = pair
    try:
        request = Request(url, headers={"User-Agent": "MarketV/1.0 (marketv.vercel.app)"})
        with urlopen(request, timeout=3) as response:
            return parse_items(response.read(1_000_000), source)
    except (OSError, ValueError, ElementTree.ParseError):
        return []


_lock = Lock()
_rows = []
_refresh = 0


TOPICS = {
    "macro": r"\b(inflation|cpi|ppi|jobs?|gdp|econom\w+|tariffs?|payrolls?|unemployment|treasur\w+|yields?|recession|consumer spending|retail sales|pce)\b",
    "equities": r"\b(stocks?|shares?|nasdaq|dow|s&p|equities|earnings|ipo|wall street|etfs?|dividends?)\b",
    "commodities": r"\b(oil|crude|gold|silver|copper|natural gas|brent|wti|opec|commodities|metals|wheat)\b",
    "banks": r"\b(fed|federal reserve|central banks?|ecb|bank of (england|japan|canada)|boj|boe|fomc|powell|rate (cuts?|hikes?))\b",
}


def headlines(hours, page, provider, topic=None):
    global _rows, _refresh
    with _lock:
        now = time.time()
        if now >= _refresh:
            with ThreadPoolExecutor(max_workers=len(FEEDS)+1) as pool:
                extra = pool.submit(provider)
                rows = [row for batch in pool.map(read_feed, FEEDS) for row in batch]
                rows.extend(extra.result())
            _rows = select(rows + _rows, now, 168)[:300]
            _refresh = now + (600 if select(rows, now, 24) else 90)
        start = (page - 1) * 3
        visible = select(_rows, time.time(), hours or 24)
        if topic:
            visible = [r for r in visible if re.search(TOPICS[topic], r["title"], re.I)]
        return visible[start:start+3]
