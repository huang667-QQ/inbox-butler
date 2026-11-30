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


_ICS_DT_RE = re.compile(
    r"DT(START|END)(?:;[^:\n]*)?:(\d{8}T\d{6}|\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})"
)
_ICS_TZ_RE = re.compile(r"DTSTART;TZID=([^:;]+):")


def _parse_ics_dt(raw: str) -> datetime | None:
    """Parse an .ics datetime (basic or ISO form). None = not a real date."""
    raw = raw.strip()
    for fmt in ("%Y%m%dT%H%M%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None


def validate_ics(body: str) -> str | None:
    """Validate a calendar invite embedded in a message body.

    Returns a human-readable problem, or None when there is no invite or
    the invite is well-formed. Checks: real calendar dates (30 February
    is not a date), end after start, and the invite time zone agreeing
    with the time zone the email text names.
    """
    if "BEGIN:VCALENDAR" not in (body or ""):
        return None
    problems = []
    dts = dict(_ICS_DT_RE.findall(body or ""))
    start_raw, end_raw = dts.get("START"), dts.get("END")
    start = _parse_ics_dt(start_raw) if start_raw else None
    end = _parse_ics_dt(end_raw) if end_raw else None
    if start_raw and start is None:
        problems.append(f"invite start {start_raw[:8]} is not a real calendar date")
    if end_raw and end is None:
        problems.append(f"invite end {end_raw[:8]} is not a real calendar date")
    if start and end and end <= start:
        problems.append("invite ends before it starts")
    elif start_raw and end_raw and end_raw <= start_raw:
        # Same check on the raw values, so an impossible date (30 Feb)
        # does not hide an end-before-start on the same line.
        problems.append("invite ends before it starts")
    tz = _ICS_TZ_RE.search(body or "")
    if tz:
        zone = tz.group(1)
        text = body or ""
        if "London" in text and zone.startswith("America/"):
            problems.append(
                f"invite time zone {zone} disagrees with the email text (London time)"
            )
        elif "Los Angeles" in text and zone.startswith("Europe/"):
            problems.append(
                f"invite time zone {zone} disagrees with the email text (Los Angeles)"
            )
    return "; ".join(problems) if problems else None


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
