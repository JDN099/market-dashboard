"""Inspect the public calendar table formats before enabling a provider."""
from html.parser import HTMLParser
from urllib.request import urlopen, Request
from datetime import datetime, timezone, timedelta


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.cell = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        if tag in {"td", "th"} and self.rows:
            self.cell = True
            self.rows[-1].append("")

    def handle_endtag(self, tag):
        if tag in {"td", "th"}:
            self.cell = False

    def handle_data(self, data):
        if self.cell and self.rows:
            self.rows[-1][-1] += data.strip() + " "


if __name__ == "__main__":
    day = (datetime.now(timezone.utc) - timedelta(days=2)).date().isoformat()
    for url in ["https://stockanalysis.com/stocks/earnings-calendar/?date="+day,
                "https://www.tipranks.com/calendars/earnings/"+day,
                "https://finance.yahoo.com/calendar/earnings?day="+day+"&size=100&offset=0",
                "https://www.marketbeat.com/earnings/latest-date-list/",
                "https://www.earningswhispers.com/calendar/"+day.replace("-","")+"/1"]:
        try:
            with urlopen(Request(url,headers={"User-Agent":"MarketV/1.0 (+https://github.com/JDN099/market-dashboard)"}),timeout=7) as response:
                page = response.read(5000000).decode("utf8","replace")
            t = Table()
            t.feed(page)
            print("Format",url,len(page),day in page,len(t.rows),str(t.rows[:3])[:530])
        except Exception as exc:
            print("Format",url,type(exc).__name__,str(exc)[:100])
