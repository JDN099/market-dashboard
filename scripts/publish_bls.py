"""Publish a rolling BLS calendar. No credentials or model calls required."""
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from economy_facts import CREDIT, URL, parse
from fed_calendar import read_fred


def download(url):
    response = subprocess.run([
        "curl", "--fail", "--silent", "--show-error", "--max-time", "40",
        "--max-filesize", "16000000", "--user-agent",
        "MarketV/1.2 (+https://github.com/JDN099/market-dashboard/issues)",
        "--compressed", url,
    ], capture_output=True)
    if response.returncode:
        raise OSError(response.stderr.decode(errors="replace")[:200])
    return response.stdout.decode("utf-8-sig")


def main():
    path = Path("calendar.json")
    old = json.loads(path.read_text()) if path.exists() else {}
    now = datetime.now(timezone.utc)
    current = now.strftime("%Y/%m")
    start = (now.date().replace(day=1) - timedelta(days=1)).strftime("%Y/%m")
    result = {k: v for k, v in old.items() if k >= start}
    backup = json.loads(Path(__file__).with_name("bls_2027.json").read_text())
    for key, rows in backup["months"].items():
        if key >= start:
            result.setdefault(key, {"checked": backup["retrieved"], "rows": rows})
    try:
        groups, generated = parse(download(URL), now)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print("::warning::Economy Facts unavailable", type(exc).__name__, str(exc)[:100])
        groups = {}
    fresh = []
    for key, rows in sorted(groups.items()):
        if key < current:
            continue
        previous = result.get(key, {})
        baseline = backup["months"].get(key, [])
        if baseline:
            expected = {tuple(row) for row in baseline}
            if expected != rows:
                print("Calendar differences", key, sorted(rows - expected), sorted(expected - rows))
        print(key, len(rows), "official releases")
        if len(rows) < max(5, len(previous.get("rows", []))) or len(rows) > 150:
            print("::warning::Retaining prior calendar for", key)
            continue
        result[key] = {"checked": now.isoformat(), "rows": sorted(rows),
                       "source": "Economy Facts", "generated": generated, "credit": CREDIT}
        fresh.append(key)
    if not fresh:
        print("::warning::No full months available. Checking limited FRED dates.")
        for key, rows in read_fred(download, now).items():
            previous = result.get(key, {})
            names = {title for _, title in rows}
            for title in names.copy():
                if sum(r[1] == title for r in previous.get("rows", [])) > sum(r[1] == title for r in rows):
                    names.remove(title)
            if len(names) < 3:
                continue
            retained = [row for row in previous.get("rows", []) if row[1] not in names]
            result[key] = {**previous, "checked": now.isoformat(),
                           "rows": sorted(retained + [list(r) for r in rows if r[1] in names]),
                           "source": "FRED", "verified_titles": sorted(names)}
    if not result:
        raise SystemExit("No schedule available")
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("Calendar months refreshed", fresh)


if __name__ == "__main__":
    main()
