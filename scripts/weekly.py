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
    for key, read in [
        ("crude", lambda: sorted(crude(download).items())[-3:]),
        ("ICSA", lambda: download("https://fred.stlouisfed.org/graph/fredgraph.csv?id=ICSA").splitlines()[-2:]),
        ("claims archive", lambda: download("https://oui.doleta.gov/unemploy/claims_arch.asp").split("2026/")[-1][:80]),
    ]:
        try:
            print("Calendar source", key, read())
        except (OSError, KeyError, ValueError, TypeError) as exc:
            print("Calendar source", key, type(exc).__name__, str(exc)[:100])
