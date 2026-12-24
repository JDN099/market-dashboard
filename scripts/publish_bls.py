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


def check_bls(result, now, download):
    """Verify current and next month independently of the rolling aggregator."""
    from bls_month import parse_month, URL as month_url
    first = now.date().replace(day=1)
    for date in (first, first + timedelta(days=32)):
        key = date.strftime("%Y/%m")
        try:
            rows = sorted(set(parse_month(download(month_url.format(month=key)))))
            names = {name for _, name in rows}
            required = {"Consumer Price Index", "Producer Price Index", "Employment Situation"}
            if (not 5 <= len(rows) <= 150 or not required <= names
                    or any(not stamp.startswith(key.replace("/", "-")) for stamp, _ in rows)):
                raise ValueError("Incomplete BLS schedule")
        except (OSError, ValueError, TypeError) as exc:
            print("::warning::BLS list unavailable", key, type(exc).__name__)
            continue
        entry = result.setdefault(key, {})
        entry.update(rows=rows, checked=now.isoformat(), partial=False,
                     source="BLS", verified_titles=sorted(names))
        print("Verified BLS list", key, len(rows))


def main():
    path = Path("calendar.json")
    old = json.loads(path.read_text()) if path.exists() else {}
    now = datetime.now(timezone.utc)
    current = now.strftime("%Y/%m")
    start = (now.date().replace(day=1) - timedelta(days=1)).strftime("%Y/%m")
    result = {k: dict(v, figures=dict(v.get("figures", {}))) for k, v in old.items() if k >= start}
    baseline_rows = {}
    for path_backup in sorted(Path(__file__).parent.glob("bls_[0-9][0-9][0-9][0-9].json")):
        backup = json.loads(path_backup.read_text())
        for key, rows in backup["months"].items():
            if key < start:
                continue
            baseline_rows[key] = rows
            entry = result.setdefault(key, {})
            previous = (entry.get("generated") if entry.get("source") == "Economy Facts"
                        else entry.get("checked"))
            if backup["retrieved"] > (previous or ""):
                entry.update(checked=backup["retrieved"], rows=rows, source="BLS",
                             partial=False, verified_titles=sorted({name for _, name in rows}))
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
        if previous.get("source") == "BLS" and generated <= previous["checked"]:
            continue
        baseline = baseline_rows.get(key, [])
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
    check_bls(result, now, download)
    current_entry = result.get(current, {})
    newest = current_entry.get("checked") if current_entry.get("source") == "BLS" else current_entry.get("generated")
    if not newest or now - datetime.fromisoformat(newest) > timedelta(hours=36):
        print("::warning::No full months available. Checking limited FRED dates.")
        for key, rows in read_fred(download, now).items():
            if result.get(key, {}).get("source") == "BLS":
                entry = result[key]
                for stamp, name in rows:
                    if [stamp, name] in entry["rows"] or (stamp, name) in entry["rows"]:
                        metrics = entry.setdefault("figures", {}).setdefault(stamp + "|" + name, {})
                        metrics["schedule_confirmed"] = now.isoformat()
                continue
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
    from official_figures import update, fred_values
    from weekly import refresh
    refresh(result, now, download)
    update(result, now, download)
    fred_values(result, now, download)
    for key, entry in result.items():
        entry["refresh_attempt"] = now.isoformat()
        if events:
            entry["macro_generated"] = generated
        elif "macro_generated" in old.get(key, {}):
            entry["macro_generated"] = old[key]["macro_generated"]
        for ref, metrics in entry.get("figures", {}).items():
            before = old.get(key, {}).get("figures", {}).get(ref, {})
            if metrics.get("actual") is not None:
                if metrics["actual"] != before.get("actual"):
                    metrics["actual_updated"] = now.isoformat()
                elif before.get("actual_updated"):
                    metrics["actual_updated"] = before["actual_updated"]
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("Calendar months refreshed", fresh)


if __name__ == "__main__":
    main()
