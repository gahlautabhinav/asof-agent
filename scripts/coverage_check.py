"""Count title-matched GDELT headlines per stock and session. Never opens prices.

Study days: prints counts only, because same-session headlines can reveal the outcome.
`--show` prints titles and is refused for study days.
"""
import argparse
import csv
import datetime as dt
import gzip
import http.client
import json
import random
import re
import time
import urllib.error
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/headlines"
URL = "https://data.gdeltproject.org/gdeltv3/gal/{:%Y%m%d%H%M}00.gal.json.gz"
UTC, NY = dt.timezone.utc, ZoneInfo("America/New_York")
START, END = "2026-07-01", "2026-12-21"
ALIASES = {k: re.compile(v) for k, v in json.loads((ROOT / "universe/aliases.json").read_text()).items()}
QUOTE_PAGE = re.compile(r"Stock (?:Price|Quote)\b.*(?:Quote|History|Chart)|Stock Quote", re.I)  # not stories
CAL = xcals.get_calendar("XNYS")


def fetch(minute):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(URL.format(minute), timeout=30) as r:
                lines = gzip.decompress(r.read()).decode("utf-8", "replace").splitlines()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return True, []
        except (OSError, EOFError, http.client.HTTPException, zlib.error):
            time.sleep(2 ** attempt)
    else:
        return False, []
    out = []
    for line in lines:
        try:
            a = json.loads(line)
        except ValueError:
            continue
        title = a.get("title") or ""
        hits = [t for t, rx in ALIASES.items() if rx.search(title)] if a.get("lang") == "en" and not QUOTE_PAGE.search(title) else []
        if hits:
            out.append({"file_time": minute.isoformat(), "date": a.get("date"), "title": title,
                        "domain": a.get("domain"), "url": a.get("url"), "tickers": hits})
    return True, out


def session_rows(day):
    """Matched headlines from the previous close to this session's close."""
    path = RAW / f"{day}.jsonl"
    session = CAL.date_to_session(day)
    start = CAL.previous_close(CAL.session_open(session)).to_pydatetime()
    end = CAL.session_close(session).to_pydatetime()
    decision = dt.datetime.fromisoformat(f"{day}T09:25").replace(tzinfo=NY)
    if not path.exists():
        minutes = [start + dt.timedelta(minutes=i) for i in range(int((end - start).total_seconds() // 60) + 1)]
        minutes = [m for m in minutes if m.minute % 15 in (1, 2, 3)]
        with ThreadPoolExecutor(12) as pool:
            results = list(pool.map(fetch, minutes))
        failed = sum(not ok for ok, _ in results)
        if failed:
            raise RuntimeError(f"{day}: {failed} files failed; not saved")
        RAW.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for _, rows in results for r in rows), encoding="utf-8")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return rows, decision


def split(rows, decision):
    """Clean: list-file time and article time both at or before the decision. Late: both after it."""
    clean, late, seen = [], [], set()
    for r in sorted(rows, key=lambda r: r["file_time"]):
        key = re.sub(r"\W+", " ", r["title"]).strip().lower()
        if key in seen:
            continue
        seen.add(key)
        listed = dt.datetime.fromisoformat(r["file_time"])
        try:
            dated = dt.datetime.fromisoformat((r["date"] or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        if listed <= decision and dated <= decision:
            clean.append(r)
        elif listed > decision and dated > decision:
            late.append(r)
    return clean, late


def main():
    p = argparse.ArgumentParser()
    p.add_argument("days", nargs="*")
    p.add_argument("--show", action="store_true")
    args = p.parse_args()
    if args.show and any(START <= d <= END for d in args.days):
        p.error("--show is not allowed on study days")
    days = args.days
    if not days:
        rng = random.Random(20261222)
        sessions = [d.strftime("%Y-%m-%d") for d in CAL.sessions_in_range(START, END)]
        days = [d for m in range(7, 13) for d in sorted(rng.sample([s for s in sessions if s[5:7] == f"{m:02}"], 2))]
    counts = []
    for day in days:
        rows, decision = session_rows(day)
        clean, late = split(rows, decision)
        for t in ALIASES:
            counts.append((day, t, sum(t in r["tickers"] for r in clean), sum(t in r["tickers"] for r in late)))
        print(day, "clean", len(clean), "late", len(late), flush=True)
        if args.show:
            for t in ALIASES:
                hits = [r["title"][:95] for r in clean + late if t in r["tickers"]]
                print(f"  {t} ({len(hits)}):", " | ".join(random.Random(1).sample(hits, min(4, len(hits)))))
    if not args.show:
        name = "coverage.csv" if not args.days else f"coverage_{'_'.join(days)}.csv"
        with (ROOT / "evidence" / name).open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["session", "ticker", "clean", "late"])
            w.writerows(counts)
        n = len(days)
        for t in ALIASES:
            c = [x for x in counts if x[1] == t]
            print(f"{t:6} sessions with clean {sum(x[2] > 0 for x in c)}/{n}, with late {sum(x[3] > 0 for x in c)}/{n}, "
                  f"median clean {sorted(x[2] for x in c)[n // 2]}, late {sorted(x[3] for x in c)[n // 2]}")
        print("stock-days with a late story:", sum(x[3] > 0 for x in counts), "of", len(counts))


if __name__ == "__main__":
    main()
