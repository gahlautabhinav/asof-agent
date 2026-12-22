"""Download daily prices from Tiingo into data/raw/prices (gitignored; never commit or print prices).

The key is read from TIINGO_API_KEY in .env and sent only as a request header. Prices come from Tiingo
under its personal-use terms. The repository keeps checksums of the files, not their contents.
"""
import csv
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from claude_cli import write_atomic
from sessions import CAL

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/prices"
URL = "https://api.tiingo.com/tiingo/daily/{}/prices?startDate={}&endDate={}&format=json"
START, END = "2026-06-01", "2026-12-21"  # June covers the pilot sessions and the 10 sessions before July 1


def key():
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "TIINGO_API_KEY" and value.strip():
            return value.strip().strip("\"'")
    raise SystemExit("TIINGO_API_KEY is missing from .env")


def download(ticker, start, end):
    request = urllib.request.Request(URL.format(ticker, start, end), headers={"Authorization": f"Token {key()}"})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{ticker}: Tiingo answered HTTP {e.code}") from None  # no request details in the error


def problems(rows, expected):
    """What is wrong with one stock's rows; an empty list means usable."""
    days, out = [r["date"][:10] for r in rows], []
    if days != expected:
        out.append(f"missing {sorted(set(expected) - set(days))}, unexpected {sorted(set(days) - set(expected))}")
    if any(not (r["low"] <= min(r["open"], r["close"]) and max(r["open"], r["close"]) <= r["high"] and r["low"] > 0) for r in rows):
        out.append("open or close outside the day's range")
    return out


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    expected = [d.strftime("%Y-%m-%d") for d in CAL.sessions_in_range(START, END)]
    with (ROOT / "universe/universe.csv").open(encoding="utf-8") as f:
        tickers = [r["ticker"] for r in csv.DictReader(f)]
    summary, bad = [], 0
    for t in tickers:
        path = RAW / f"{t}.json"
        if not path.exists():
            write_atomic(path, json.dumps(download(t, START, END)))
        rows = json.loads(path.read_text(encoding="utf-8"))
        found = problems(rows, expected)
        bad += bool(found)
        splits = [r["date"][:10] for r in rows if r["splitFactor"] != 1]
        summary.append({"ticker": t, "sessions": len(rows), "split_dates": splits, "problems": found,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        print(t, len(rows), "sessions; splits:", splits or "none", "; problems:", found or "none", flush=True)
    (ROOT / "evidence/prices.json").write_text(json.dumps(
        {"source": "Tiingo end-of-day", "start": START, "end": END, "files": summary}, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
