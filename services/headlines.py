"""Fallback headlines: use only timestamped, attributed links, not article bodies."""
from datetime import timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

FEEDS = (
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


def fallback_news():
    for source, url in FEEDS:
        try:
            request = Request(url, headers={"User-Agent": "MarketV/1.0 (marketv.vercel.app)"})
            with urlopen(request, timeout=3) as response:
                yield parse_items(response.read(1_000_000), source)
        except (OSError, ValueError, ElementTree.ParseError):
            continue
