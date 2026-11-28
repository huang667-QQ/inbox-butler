"""Kill switch: one action stops everything, immediately, mid-run.

Checked before every action. Triggered by creating a non-empty file at
KILL_SWITCH_PATH (default: ./kill.switch) or by setting
IB_KILL_SWITCH=1. Pending actions are cancelled, not finished.
"""

import os
from pathlib import Path

from . import config


def is_armed() -> bool:
    if os.environ.get("IB_KILL_SWITCH") == "1":
        return True
    p = Path(config.KILL_SWITCH_PATH)
    return p.exists() and p.read_text(encoding="utf-8").strip() != ""


def arm(reason: str = "manual") -> None:
    Path(config.KILL_SWITCH_PATH).write_text(reason, encoding="utf-8")


def disarm() -> None:
    p = Path(config.KILL_SWITCH_PATH)
    if p.exists():
        p.unlink()
