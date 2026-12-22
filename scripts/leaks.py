"""The experiment's deliberate leaks, kept apart from the strict gateway.

Arms U and T show late stories; arm O states the outcome. Each leak has its own type, so the prompt
builder can refuse it in every other arm.
"""
import datetime as dt
from dataclasses import dataclass

from gateway import Record, read_time


@dataclass(frozen=True)
class LateStory:
    """A story first listed between the decision time and the close."""
    record: Record
    first_seen: dt.datetime
    decision: dt.datetime


@dataclass(frozen=True)
class Outcome:
    direction: str  # UP or DOWN
    decision: dt.datetime


def late_stories(records, decision, close):
    """The registered rule: first seen after the decision and by the close, article time also after the decision."""
    (decision, _), (close, _) = read_time(decision), read_time(close)
    out = []
    for r in records:
        first_seen, _ = read_time(r.first_seen_time)
        event, _ = read_time(r.event_time)
        if first_seen and event and decision < first_seen <= close and event > decision:
            out.append(LateStory(r, first_seen, decision))
    return out
