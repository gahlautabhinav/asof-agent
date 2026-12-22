"""Date filter quoted from HKUDS/AI-Trader, for a comparison test only.

Source: https://github.com/HKUDS/AI-Trader/blob/81d570bb5009bf1346583fc3ec72a3dc0daa5b37/agent_tools/tool_jina_search.py
(commit of 2025-11-03, the last version of this file before it was removed in 2026).
Copyright (c) 2025 HKUDS. MIT License; full text in AI-Trader-LICENSE.txt.

`parse_date_to_standard` is copied unchanged apart from its docstring. `keeps` restates the keep-or-drop
branch of `_jina_search` as a function of one date, without the network code. It leaves out one branch:
the original keeps every result when TODAY_DATE is not set.

The authors' comment "If unable to parse date, keep this result" shows that keeping undated and
unparseable results was a choice. Missing negative time-zone offsets looks like an oversight.
"""
import re
from datetime import datetime, timedelta


def parse_date_to_standard(date_str: str) -> str:
    if not date_str or date_str == "unknown":
        return "unknown"

    # Handle relative time formats
    if "ago" in date_str.lower():
        try:
            now = datetime.now()
            if "hour" in date_str.lower():
                hours = int(re.findall(r"\d+", date_str)[0])
                target_date = now - timedelta(hours=hours)
            elif "day" in date_str.lower():
                days = int(re.findall(r"\d+", date_str)[0])
                target_date = now - timedelta(days=days)
            elif "week" in date_str.lower():
                weeks = int(re.findall(r"\d+", date_str)[0])
                target_date = now - timedelta(weeks=weeks)
            elif "month" in date_str.lower():
                months = int(re.findall(r"\d+", date_str)[0])
                target_date = now - timedelta(days=months * 30)  # Approximate handling
            else:
                return "unknown"
            return target_date.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            pass

    # Handle ISO 8601 format, such as "2025-10-01T08:19:28+00:00"
    try:
        if "T" in date_str and ("+" in date_str or "Z" in date_str or date_str.endswith("00:00")):
            # Remove timezone information, keep only date and time part
            if "+" in date_str:
                date_part = date_str.split("+")[0]
            elif "Z" in date_str:
                date_part = date_str.replace("Z", "")
            else:
                date_part = date_str

            # Parse ISO format
            if "." in date_part:
                # Handle microseconds part, such as "2025-10-01T08:19:28.123456"
                parsed_date = datetime.strptime(date_part.split(".")[0], "%Y-%m-%dT%H:%M:%S")
            else:
                # Standard ISO format "2025-10-01T08:19:28"
                parsed_date = datetime.strptime(date_part, "%Y-%m-%dT%H:%M:%S")
            return parsed_date.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass

    # Handle other common formats
    try:
        # Handle "May 31, 2025" format
        if "," in date_str and len(date_str.split()) >= 3:
            parsed_date = datetime.strptime(date_str, "%b %d, %Y")
            return parsed_date.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass

    try:
        # Handle "2025-10-01" format
        if re.match(r"\d{4}-\d{2}-\d{2}$", date_str):
            parsed_date = datetime.strptime(date_str, "%Y-%m-%d")
            return parsed_date.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass

    # If unable to parse, return original string
    return date_str


def keeps(raw_date: str, today_date: str) -> bool:
    standardized_date = parse_date_to_standard(raw_date)
    # If unable to parse date, keep this result
    if standardized_date == "unknown" or standardized_date == raw_date:
        return True
    return today_date > standardized_date
