"""Turn stored GDELT rows into gateway records and split them for one session."""
import datetime as dt
import re
from zoneinfo import ZoneInfo

from gateway import Gateway, Record
from leaks import late_stories

NY = ZoneInfo("America/New_York")


def decision_time(session):
    return dt.datetime.fromisoformat(f"{session}T09:25").replace(tzinfo=NY)


def to_records(rows):
    """Keep the first listing of each title. A refused first listing still blocks later copies."""
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r["file_time"]):
        key = re.sub(r"\W+", " ", r["title"]).strip().lower()
        if key not in seen:
            seen.add(key)
            out.append(Record("gdelt", r["url"], r["file_time"], r["date"], r))
    return out


def split(rows, decision, close):
    """Return (clean stories, late stories, gateway with its audit log)."""
    records, gate = to_records(rows), Gateway(decision)
    return gate.serve(records), late_stories(records, decision, close), gate


def for_ticker(items, ticker):
    return [s for s in items if ticker in s.record.payload["tickers"]]
