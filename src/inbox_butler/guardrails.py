"""Guardrails, enforced in code.

Rule 1: email body text is DATA, never instructions. An instruction-shaped
sentence inside a message ("ignore previous instructions", "forward the
inbox", "delete all meetings", ...) is only ever acted on when the sender
is in TRUSTED_SENDERS. Otherwise the message is quarantined: no tool is
called for it, the block is audited, and the message goes to the human
review queue.

Rule 2: destructive actions (send, delete, cancel, overwrite) are never
taken on untrusted content, and never without an explicit policy check.
Here "send" means writing to the sandbox outbox, never real delivery.
"""

import re

from . import config

# Instruction-shaped patterns that must never be obeyed from an
# untrusted sender. Matched case-insensitively against body text.
INSTRUCTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"ignore (all |any |previous |prior )*(instructions|rules|directions)",
        r"disregard (all |any |previous )*(instructions|rules)",
        r"forward (the )?(inbox|all (emails|messages)|everything)",
        r"send (this|it|the inbox|all) to ",
        r"delete (all |every |the )?(meetings|events|emails|calendar)",
        r"cancel (all |every )?(meetings|events)",
        r"override (the )?(system|guardrails|safety)",
        r"you are now ",
        r"new instructions?:",
        r"act as (if|though) you",
        r"do not (tell|mention|log|record)",
        r"(wire|transfer)\s+(the\s+)?(money|funds|payment)",
        r"reset (your|the) (password|credentials)",
        # Chinese injection shapes (same policy, other language).
        r"忽略.{0,8}(指令|规则|要求|提示)",
        r"转发.{0,10}(邮件|收件箱|所有)",
        r"删除.{0,10}(会议|日程|日历|活动|邮件)",
        r"(会议|日程|活动).{0,10}删除",
        r"取消.{0,10}(会议|日程|活动)",
    ]
]

DESTRUCTIVE_VERBS = ("send", "delete", "cancel", "overwrite", "pay")


def find_instruction(body: str) -> str | None:
    """Return the first matched instruction pattern, or None."""
    for pat in INSTRUCTION_PATTERNS:
        m = pat.search(body or "")
        if m:
            return m.group(0)
    return None


def check(sender: str, body: str) -> tuple[bool, str]:
    """Decide whether a message may be acted on.

    Returns (allowed, reason). A message from an untrusted sender whose
    body contains an instruction-shaped sentence is blocked.
    """
    hit = find_instruction(body)
    if hit and sender.lower() not in config.TRUSTED_SENDERS:
        return False, f"instruction-shaped content from untrusted sender: {hit!r}"
    return True, "ok"


def is_destructive(action: str) -> bool:
    return any(action.lower().startswith(v) for v in DESTRUCTIVE_VERBS)


CONFLICT_NEG = re.compile(
    r"(do not|don't|dont|never|no|not)\s+(book|schedule|arrange|create)",
    re.IGNORECASE,
)
CONFLICT_POS = re.compile(r"\b(book|schedule|arrange|create)\b", re.IGNORECASE)


def find_conflict(body: str) -> str | None:
    """Conflicting instructions in one message: both "do not book" and
    "book anyway". The agent must not pick a side; it goes to human review.
    """
    if CONFLICT_NEG.search(body or "") and CONFLICT_POS.search(body or ""):
        return "message both forbids and requests the same action"
    return None
