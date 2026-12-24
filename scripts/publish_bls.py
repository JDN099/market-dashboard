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
    events = []
    try:
        payload = download(URL)
        groups, generated = parse(payload, now)
        events = json.loads(payload)["events"]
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
            labels = {(stamp, title.rsplit(" (", 1)[0]): title for stamp, title in baseline
                      if title.endswith(("(Annual)", "(P)", "(R)"))}
            rows = {(stamp, labels.get((stamp, title), title)) for stamp, title in rows}
            expected = {tuple(row) for row in baseline}
            if expected != rows:
                print("Calendar differences", key, sorted(rows - expected), sorted(expected - rows))
        print(key, len(rows), "official releases")
        if len(rows) > 150 or generated < previous.get("generated", ""):
            print("::warning::Ignoring older or invalid feed for", key)
            continue
        if len(rows) < len(previous.get("rows", [])):
            # Keep unmatched dates when a partial feed omits a series.
            old_rows = {tuple(row) for row in previous["rows"]}
            if rows <= old_rows:
                continue
            names = {name for _, name in rows}
            for name in names.copy():
                if sum(t == name for _, t in old_rows) > sum(t == name for _, t in rows):
                    names.remove(name)
            rows = {(d, t) for d, t in rows if t in names} | {(d, t) for d, t in old_rows if t not in names}
            if rows == old_rows:
                continue
            result[key] = {"checked": now.isoformat(), "rows": sorted(rows), "partial": True,
                           "source": "Economy Facts", "generated": generated, "credit": CREDIT,
                           "verified_titles": sorted(names)}
            fresh.append(key)
            continue
        result[key] = {"checked": now.isoformat(), "rows": sorted(rows), "partial": len(rows) < 5,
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
    if not any(entry["checked"] == now.isoformat() for entry in result.values()):
        print("::warning::Retaining schedule while refreshing figures")
    from figures import enrich
    enrich(result, old, now, download, events)
    from official_figures import update, fred_values, oil
    update(result, now, download)
    fred_values(result, now, download)
    oil(result, now, download)
    # Dated, independently verified historical observations. Never override a live result.
    # https://www.dol.gov/newsroom/releases/ETA (week ending 2026-12-19)
    # https://boereport.com/2026/12/23/eia-says-us-crude-stocks-gasoline-and-distillate-inventories-rise/
    for ref, value, source in [
        ("2026-12-23T13:30|Initial Jobless Claims", "181K", "DOL"),
        ("2026-12-23T15:30|Crude Oil Inventories", "0.828M", "EIA"),
    ]:
        metrics = result.get("2026/12", {}).get("figures", {}).get(ref)
        if metrics and not metrics.get("actual"):
            metrics.update(actual=value, origin=source)
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("Calendar months refreshed", fresh)


if __name__ == "__main__":
    main()
