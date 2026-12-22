"""Point-in-time gateway: the only way data reaches a prompt.

A record is served only if both of its times are readable, carry a timezone and are at or before the
simulated time. Everything else is refused and logged. There is no option to relax this; the
experiment's deliberate leaks live in leaks.py.
"""
import datetime as dt
import json
from dataclasses import dataclass
from typing import Any

_KEY = object()


@dataclass(frozen=True)
class Record:
    """Raw input. Times are ISO strings or datetimes, exactly as the source gave them."""
    source: str
    id: str
    first_seen_time: Any
    event_time: Any
    payload: dict


@dataclass(frozen=True)
class Served:
    """A record the gateway let through. Only Gateway can create one."""
    record: Record
    first_seen: dt.datetime
    event: dt.datetime
    as_of: dt.datetime
    key: Any = None

    def __post_init__(self):
        if self.key is not _KEY:
            raise TypeError("Served records come only from Gateway.serve")


def read_time(value):
    """Return (UTC datetime, None) or (None, reason)."""
    if value is None or (isinstance(value, str) and value.strip().lower() in ("", "unknown")):
        return None, "undated"
    if isinstance(value, str):
        text = value.strip()
        try:
            value = dt.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
        except ValueError:
            return None, "unreadable"
    if not isinstance(value, dt.datetime):
        return None, "unreadable"
    if value.utcoffset() is None:
        return None, "no timezone"
    try:
        return value.astimezone(dt.timezone.utc), None
    except OverflowError:
        return None, "unreadable"


class Gateway:
    def __init__(self, as_of):
        self.as_of, problem = read_time(as_of)
        if problem:
            raise ValueError(f"simulated time: {problem}")
        self.audit = []

    def serve(self, records):
        out = []
        for r in records:
            first_seen, bad_seen = read_time(r.first_seen_time)
            event, bad_event = read_time(r.event_time)
            if bad_seen or bad_event:
                reason = f"first_seen_time {bad_seen}" if bad_seen else f"event_time {bad_event}"
            elif first_seen > self.as_of or event > self.as_of:
                reason = "after simulated time"
            else:
                reason = None
                out.append(Served(r, first_seen, event, self.as_of, _KEY))
            self.audit.append({"as_of": self.as_of.isoformat(), "source": r.source, "id": r.id,
                               "first_seen_time": str(r.first_seen_time), "event_time": str(r.event_time),
                               "served": reason is None, "reason": reason})
        return out

    def write_audit(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(a) + "\n" for a in self.audit), encoding="utf-8", newline="\n")
