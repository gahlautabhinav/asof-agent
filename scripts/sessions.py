"""Exchange session times. Every module takes these from here, so no caller can pass a wrong close."""
import datetime as dt
from functools import lru_cache
from typing import NamedTuple
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

NY, UTC = ZoneInfo("America/New_York"), dt.timezone.utc
CAL = xcals.get_calendar("XNYS")


class Times(NamedTuple):
    previous_close: dt.datetime
    decision: dt.datetime
    close: dt.datetime


@lru_cache(maxsize=None)
def times(session):
    s = CAL.date_to_session(session)
    decision = dt.datetime.fromisoformat(f"{session}T09:25").replace(tzinfo=NY).astimezone(UTC)
    return Times(CAL.session_close(CAL.previous_session(s)).to_pydatetime(), decision, CAL.session_close(s).to_pydatetime())
