"""The experiment's deliberate leaks, kept apart from the strict gateway.

Arms U and T show late stories; arm O states the outcome. Each leak has its own type, made only here,
so the prompt builder can refuse it in every other arm.
"""
import datetime as dt
from dataclasses import InitVar, dataclass
from typing import Any

from gateway import Record, freeze, read_time
from sessions import times

_KEY = object()


@dataclass(frozen=True)
class LateStory:
    """A story first listed between the decision time and the close."""
    record: Record
    first_seen: dt.datetime
    session: str
    key: InitVar[Any] = None

    def __post_init__(self, key):
        if key is not _KEY:
            raise TypeError("late stories come only from leaks.late_stories")


@dataclass(frozen=True)
class Outcome:
    ticker: str
    direction: str
    session: str
    key: InitVar[Any] = None

    def __post_init__(self, key):
        if key is not _KEY or self.direction not in ("UP", "DOWN"):
            raise TypeError("outcomes come only from leaks.outcome")


def late_stories(records, session):
    """The registered rule: first seen after the decision and by the close, article time also after the decision."""
    t, out = times(session), []
    for r in records:
        first_seen, _ = read_time(r.first_seen_time)
        event, _ = read_time(r.event_time)
        if first_seen and event and t.decision < first_seen <= t.close and event > t.decision:
            out.append(LateStory(freeze(r), first_seen, session, _KEY))
    return out


def outcome(bar, session):
    """The session's own direction from its price bar, or None if it closed where it opened."""
    p = bar.payload
    if p["session"] != session or read_time(bar.event_time)[0] != times(session).close:
        raise ValueError("the outcome needs this session's own price bar, timed at its close")
    if p["open"] == p["close"]:
        return None
    return Outcome(p["ticker"], "UP" if p["close"] > p["open"] else "DOWN", session, _KEY)
