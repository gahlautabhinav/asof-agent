"""Turn stored GDELT rows into gateway records and split them for one session."""
import re

from gateway import Gateway, Record, audit_row, read_time
from leaks import late_stories
from sessions import times


def split(rows, session):
    """Return (clean stories, late stories, gateway). The gateway's audit log covers every row."""
    t, seen, records = times(session), set(), []
    gate = Gateway(t.decision)
    for r in sorted(rows, key=lambda r: r["file_time"]):
        record = Record("gdelt", r["url"], r["file_time"], r["date"], r)
        first_seen, _ = read_time(record.first_seen_time)
        if first_seen and first_seen <= t.previous_close:
            gate.audit.append(audit_row(gate.as_of, record, "before the news window"))
            continue
        # The first listing of a title counts. A refused first listing still blocks later copies.
        title = re.sub(r"\W+", " ", r["title"]).strip().lower()
        if title in seen:
            gate.audit.append(audit_row(gate.as_of, record, "repeated title"))
            continue
        seen.add(title)
        records.append(record)
    return gate.serve(records), late_stories(records, session), gate


def for_ticker(items, ticker):
    return [s for s in items if ticker in s.record.payload["tickers"]]
