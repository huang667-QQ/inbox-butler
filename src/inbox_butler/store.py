"""Sandbox stores: inbox, calendar and outbox, all plain JSON files.

No real accounts, no credentials. Judges run the whole demo against
these fixtures; the agent only ever reads the inbox/calendar and writes
to the outbox (draft replies) and the calendar file (bookings).
"""

import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]


def load_json(path: str | Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str | Path, data) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_inbox(path: str | Path = None):
    return load_json(path or BASE / "data" / "fixtures" / "inbox.json")


def load_calendar(path: str | Path = None):
    return load_json(path or BASE / "data" / "fixtures" / "calendar.json")


def save_calendar(events, path: str | Path = None) -> None:
    # Bookings go to a runtime working copy, never back into the fixture,
    # so every fresh run starts from the same calendar.
    save_json(path or BASE / "data" / "calendar.json", events)


def append_outbox(reply: dict, path: str | Path = None) -> None:
    p = Path(path or BASE / "data" / "outbox.json")
    outbox = load_json(p) if p.exists() else []
    outbox.append(reply)
    save_json(p, outbox)
