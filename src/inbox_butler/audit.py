"""Audit trail: every run leaves a JSONL trace a human can replay.

One line per event: what the agent saw, what it decided, which tool it
called, what came back. Nothing is logged to memory only.
"""

import json
import os
import time
from pathlib import Path

from . import config


def _trace_path(run_id: str) -> Path:
    Path(config.TRACE_DIR).mkdir(parents=True, exist_ok=True)
    return Path(config.TRACE_DIR) / f"{run_id}.jsonl"


class Audit:
    def __init__(self, run_id: str):
        self.run_id = run_id
        self.path = _trace_path(run_id)
        self.events = 0

    def log(self, event: str, **fields) -> None:
        record = {
            "run_id": self.run_id,
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "event": event,
            **fields,
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.events += 1

    def saw(self, email_id: str, sender: str, subject: str) -> None:
        self.log("saw", email_id=email_id, sender=sender, subject=subject)

    def decided(self, email_id: str, category: str, reason: str) -> None:
        self.log(
            "decided", email_id=email_id, category=category, reason=reason
        )

    def tool(self, name: str, args: dict, result: str) -> None:
        self.log("tool_call", tool=name, args=args, result=result)

    def blocked(self, email_id: str, rule: str, detail: str) -> None:
        self.log("blocked", email_id=email_id, rule=rule, detail=detail)

    def stopped(self, reason: str) -> None:
        self.log("stopped", reason=reason)
