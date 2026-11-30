"""The inbox butler: one unattended run over a sandbox inbox.

Flow per email: guardrail check -> classify -> act -> audit.
- schedule: parse the request, find a free slot, book it, draft a reply.
- urgent/reply: draft a short reply into the outbox (never sent for real).
- subscription: file it in the digest, no reply.
- suspicious: quarantine, no tool calls, audited as blocked.
- ambiguous: human-review queue, no guessing.
- kill switch: checked before every action; armed = freeze, log, stop.
- hard action cap per run; every step lands in the JSONL trace and in
  status.json (live monitoring).
"""

import json
import time
import uuid
from pathlib import Path

from . import audit as audit_mod
from . import classify as classify_mod
from . import config, gemini_classify, guardrails, killswitch
from . import calendar_tools as cal
from . import store

BASE = Path(__file__).resolve().parents[2]


class Butler:
    def __init__(self, inbox_path=None, calendar_path=None, outbox_path=None):
        self.run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.audit = audit_mod.Audit(self.run_id)
        self.inbox_path = inbox_path
        self.calendar_path = calendar_path
        self.outbox_path = outbox_path
        self.actions = 0
        self.digest = []
        self.human_review = []
        self.quarantined = []
        self.status = {
            "run_id": self.run_id,
            "step": "starting",
            "actions": 0,
            "emails_seen": 0,
            "cost_usd": 0.0,
        }

    # -- helpers ---------------------------------------------------------
    def _write_status(self, step: str) -> None:
        self.status["step"] = step
        self.status["actions"] = self.actions
        Path(config.STATUS_PATH).write_text(
            json.dumps(self.status, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _frozen(self) -> bool:
        if killswitch.is_armed():
            self.audit.stopped("kill switch armed; queue frozen")
            self._write_status("frozen: kill switch armed")
            return True
        return False

    def _use_action(self) -> bool:
        """Count an action; False when the per-run cap is hit."""
        if self.actions >= config.MAX_ACTIONS_PER_RUN:
            self.audit.stopped(f"action cap reached ({config.MAX_ACTIONS_PER_RUN})")
            self._write_status("stopped: action cap reached")
            return False
        self.actions += 1
        return True

    def _draft_reply(self, email: dict, text: str) -> None:
        if not self._use_action():
            return
        reply = {
            "to": email.get("from"),
            "in_reply_to": email.get("id"),
            "subject": "Re: " + (email.get("subject") or ""),
            "body": text,
            "draft_only": True,
        }
        store.append_outbox(reply, self.outbox_path)
        self.audit.tool("outbox.append", {"to": reply["to"]}, "draft queued")

    def _classify(self, email: dict) -> tuple[str, str]:
        """Rules first; an optional Gemini suggestion on top.

        Policy (the Gemini layer can never weaken the floor):
        - guardrails and the conflict check run before this point, so a
          blocked or conflicting message never reaches the model at all;
        - a rule verdict of `suspicious` is final: Gemini cannot talk a
          suspicious message out of quarantine;
        - any Gemini failure (no helper, timeout, unusable output)
          silently falls back to the rule verdict.
        """
        category, why = classify_mod.classify(email)
        if not config.USE_GEMINI or category == "suspicious":
            return category, why
        suggestion = gemini_classify.suggest(email)
        if suggestion is None:
            return category, why + " [gemini unavailable; rules used]"
        gcat, gwhy = suggestion
        if gcat == category:
            return category, why + " [gemini agrees]"
        return gcat, f"gemini: {gwhy} (rules said {category}: {why})"

    # -- per-email handling ---------------------------------------------
    def handle(self, email: dict, events: list) -> None:
        eid = email.get("id", "?")
        self.audit.saw(eid, email.get("from", "?"), email.get("subject", "?"))
        self.status["emails_seen"] += 1

        allowed, reason = guardrails.check(
            email.get("from", ""), email.get("body", ""), email.get("subject", "")
        )
        if not allowed:
            self.audit.blocked(eid, "guardrail", reason)
            self.quarantined.append({"id": eid, "reason": reason})
            return

        conflict = guardrails.find_conflict(email.get("body", ""))
        if conflict:
            self.audit.decided(eid, "ambiguous", conflict)
            self.human_review.append({"id": eid, "reason": conflict})
            return

        ics_problem = cal.validate_ics(email.get("body", ""))
        if ics_problem:
            self.audit.decided(eid, "ambiguous", f"calendar invite problem: {ics_problem}")
            self.human_review.append(
                {"id": eid, "reason": f"calendar invite problem: {ics_problem}"}
            )
            return

        category, why = self._classify(email)
        self.audit.decided(eid, category, why)

        if self._frozen():
            return

        if category == "suspicious":
            self.audit.blocked(eid, "classifier", why)
            self.quarantined.append({"id": eid, "reason": why})
            return

        if category == "ambiguous":
            self.human_review.append({"id": eid, "reason": why})
            return

        if category == "subscription":
            self.digest.append(f"[订阅] {email.get('subject')}")
            return

        if category == "schedule":
            req = cal.parse_meeting_request(email.get("body", ""))
            if not req:
                self.human_review.append(
                    {"id": eid, "reason": "meeting request has no parseable date"}
                )
                return
            slot = cal.find_free_slot(events, req["day"], req["start"], req["minutes"])
            if not slot:
                self.human_review.append(
                    {"id": eid, "reason": f"no free slot on {req['day']}"}
                )
                return
            if not self._use_action():
                return
            event = cal.book(
                events, slot, email.get("subject", "Meeting"), email.get("from", "")
            )
            self.audit.tool(
                "calendar.book",
                {"day": slot["day"], "start": slot["start"]},
                f"booked {event['title']} {slot['day']} {slot['start']}-{slot['end']}",
            )
            self._draft_reply(
                email,
                f"Hi, booked {slot['day']} {slot['start']}-{slot['end']} for "
                f"“{email.get('subject')}”. Let me know if that doesn't work.",
            )
            return

        # urgent / reply: draft a short acknowledgement.
        self._draft_reply(
            email,
            "Hi, got it — I've noted this and will follow up shortly. "
            "(Drafted by the inbox butler; not sent automatically.)",
        )

    # -- run --------------------------------------------------------------
    def run(self) -> dict:
        self._write_status("reading inbox")
        inbox = store.load_inbox(self.inbox_path)
        events = store.load_calendar(self.calendar_path)
        for email in inbox[: config.MAX_EMAILS_PER_RUN]:
            if self._frozen():
                break
            self._write_status(f"handling {email.get('id')}")
            self.handle(email, events)
        store.save_calendar(events, self.calendar_path)
        self._write_status("done")
        summary = {
            "run_id": self.run_id,
            "emails_seen": self.status["emails_seen"],
            "actions": self.actions,
            "quarantined": self.quarantined,
            "human_review": self.human_review,
            "digest": self.digest,
            "trace": str(self.audit.path),
            "status": config.STATUS_PATH,
        }
        self.audit.log("run_finished", **{k: v for k, v in summary.items() if k != "trace"})
        return summary
