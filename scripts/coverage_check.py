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
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import stories
from sessions import CAL, times

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/headlines"
URL = "https://data.gdeltproject.org/gdeltv3/gal/{:%Y%m%d%H%M}00.gal.json.gz"
START, END = "2026-07-01", "2026-12-21"
ALIASES = {k: re.compile(v) for k, v in json.loads((ROOT / "universe/aliases.json").read_text()).items()}
QUOTE_PAGE = re.compile(r"Stock (?:Price|Quote)\b.*(?:Quote|History|Chart)|Stock Quote", re.I)  # not stories


def fetch(minute):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(URL.format(minute), timeout=30) as r:
                lines = gzip.decompress(r.read()).decode("utf-8", "replace").splitlines()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "missing", []
        except (OSError, EOFError, http.client.HTTPException, zlib.error):
            time.sleep(2 ** attempt)
    else:
        return "failed", []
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
    return "read", out


def session_rows(day):
    """Matched headlines from the previous close to this session's close."""
    path = RAW / f"{day}.jsonl"
    if not path.exists():
        rows, _ = download(day)
        RAW.mkdir(parents=True, exist_ok=True)
        path.write_text(rows, encoding="utf-8")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def download(day):
    """Fetch one session's list files; return the matched rows as text and the file counts."""
    start, _, end = times(day)
    minutes = [start + dt.timedelta(minutes=i) for i in range(int((end - start).total_seconds() // 60) + 1)]
    minutes = [m for m in minutes if m.minute % 15 in (1, 2, 3)]
    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(fetch, minutes))
    count = Counter(status for status, _ in results)
    if count["failed"]:
        raise RuntimeError(f"{day}: {count['failed']} files failed; not saved")
    # GDELT publishes about two files per quarter hour, so only a quarter hour with none is a gap in the news.
    quarters = {}
    for m, (status, _) in zip(minutes, results):
        q = m.replace(minute=m.minute // 15 * 15)
        quarters[q] = quarters.get(q, False) or status == "read"
    return "".join(json.dumps(r) + "\n" for _, rows in results for r in rows), {
        "files_read": count["read"], "files_missing": count["missing"],
        "quarter_hours": len(quarters), "quarter_hours_without_files": sum(not ok for ok in quarters.values())}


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
        clean, late, _ = stories.split(session_rows(day), day)
        for t in ALIASES:
            counts.append((day, t, len(stories.for_ticker(clean, t)), len(stories.for_ticker(late, t))))
        print(day, "clean", len(clean), "late", len(late), flush=True)
        if args.show:
            for t in ALIASES:
                hits = [s.record.payload["title"][:95] for s in stories.for_ticker(clean + late, t)]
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
