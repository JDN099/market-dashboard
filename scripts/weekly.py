"""Independent weekly source checks. Read only exact, completed reporting weeks."""
import json
from datetime import timedelta
from urllib.parse import urlencode


def crude(download):
    query = urlencode({"api_key":"DEMO_KEY", "frequency":"weekly", "data[0]":"value",
                       "facets[series][]":"WCESTUS1", "sort[0][column]":"period",
                       "sort[0][direction]":"desc", "length":6})
    payload = json.loads(download("https://api.eia.gov/v2/petroleum/stoc/wstk/data/?" + query))
    records = payload["response"]["data"]
    print("Calendar EIA weekly", records[:1])
    return {row["period"]: int(row["value"]) for row in records
            if row["series"] == "WCESTUS1" and row["units"] == "MBBL"}


def check_sources(download):
    import re
    for url in ("https://oui.doleta.gov/unemploy/claims_arch.asp", "https://www.dol.gov/rss/releases.xml", "https://oui.doleta.gov/unemploy/claims.asp"):
        try:
            raw = download(url)
            print("Calendar claims", url, len(raw), re.findall(r"(?i)<title>(.*?)</title>", raw)[:1])
            print("Calendar links", re.findall(r'(?i)href=["\x27]([^"\x27]+(?:pdf|csv|xls))', raw)[:5])
            print("Calendar dates", re.findall(r'.{0,60}(?:122326|12/23/26|December 23, 2026|December 19, 2026|12/19/2026|12/19/26).{0,75}',raw)[:3])
        except OSError as exc:
            print("Calendar claims",url, str(exc)[:90])
