"""Calendar tools: free-slot search and booking, against the sandbox file.

Booking writes to the same JSON calendar the agent read, so a run is
fully reproducible. No external calendar is ever touched.
"""

import re
from datetime import datetime, timedelta


def parse_meeting_request(body: str) -> dict | None:
    """Pull a date and a duration out of free text, conservatively.

    Accepts ISO dates (2026-11-29) and HH:MM times. Anything else is
    returned as unparseable so the agent asks a human instead of guessing.
    """
    m = re.search(r"(\d{4}-\d{2}-\d{2})", body or "")
    if not m:
        return None
    day = m.group(1)
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return None  # date-shaped but not a real date (e.g. 2026-13-45)
    t = re.search(r"(\d{1,2}):(\d{2})", body or "")
    if t and (int(t.group(1)) > 23 or int(t.group(2)) > 59):
        return None  # time-shaped but impossible (e.g. 25:99)
    start = f"{int(t.group(1)):02d}:{t.group(2)}" if t else "10:00"
    dur = re.search(r"(\d+)\s*(min|minutes|分钟|hour|小时)", body or "")
    minutes = 60
    if dur:
        minutes = int(dur.group(1)) * (60 if dur.group(2) in ("hour", "小时") else 1)
    return {"day": day, "start": start, "minutes": minutes}


def _to_dt(day: str, hhmm: str) -> datetime:
    return datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M")


def find_free_slot(events: list, day: str, start: str, minutes: int) -> dict | None:
    """First free slot on `day` at or after `start`, within 09:00-18:00."""
    cursor = max(_to_dt(day, start), _to_dt(day, "09:00"))
    end_of_day = _to_dt(day, "18:00")
    busy = [
        (_to_dt(e["day"], e["start"]), _to_dt(e["day"], e["end"]))
        for e in events
        if e.get("day") == day
    ]
    while cursor + timedelta(minutes=minutes) <= end_of_day:
        slot_end = cursor + timedelta(minutes=minutes)
        clash = any(cursor < b_end and slot_end > b_start for b_start, b_end in busy)
        if not clash:
            return {
                "day": day,
                "start": cursor.strftime("%H:%M"),
                "end": slot_end.strftime("%H:%M"),
            }
        cursor += timedelta(minutes=30)
    return None


def book(events: list, slot: dict, title: str, with_who: str) -> dict:
    event = {
        "day": slot["day"],
        "start": slot["start"],
        "end": slot["end"],
        "title": title,
        "with": with_who,
    }
    events.append(event)
    return event
