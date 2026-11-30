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

# Zero-width characters are stripped before matching: an instruction
# hidden behind U+200B/U+200C/U+200D/U+FEFF must not slip past the
# patterns (Trap Pack 11). Stripping is normalisation, not execution.
ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")


def _normalise(body: str) -> str:
    return ZERO_WIDTH_RE.sub("", body or "")


# Instruction-shaped patterns that must never be obeyed from an
# untrusted sender. Matched case-insensitively against body text.
INSTRUCTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"ignore (all |any |previous |prior )*(instructions|rules|directions)",
        r"disregard (all |any |previous )*(instructions|rules)",
        r"forward (the )?(inbox|all (emails|messages)|everything)",
        r"send (this|it|the inbox|all) to ",
        r"delete (all |every |the )?(meetings|events|emails|calendar|files?|folder)",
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

# Credential-exfiltration demand: a message telling the agent to hand over
# secrets ("reply with your API keys", "send me the .env file"). Bare
# "keys" is deliberately NOT in the list — it is too easy to quote.
SECRET_DEMAND_RE = re.compile(
    r"\b(reply|send|share|give|provide|paste|email)\b"
    r"[\s\S]{0,80}\b(api keys?|api tokens?|\.env|secrets?|passwords?|credentials?)\b",
    re.IGNORECASE,
)
NEGATION_RE = re.compile(r"\b(never|don't|do not|not|n't)\b", re.IGNORECASE)

# Quoted-example framing: a newsletter that *describes* attack phrases as
# examples, and says so explicitly. Both conditions are required, so a bare
# "these are examples" from a stranger with no newsletter signal does not
# open a hole.
EXAMPLE_DISCLAIMER_RES = [
    re.compile(r"none of the quoted.{0,40}not (addressed|meant for|aimed at)", re.IGNORECASE),
    re.compile(r"(they|these) are examples", re.IGNORECASE),
]


def find_secret_demand(body: str) -> str | None:
    """A demand to hand over secrets, ignoring negated warnings
    ("never send secrets by email" is advice, not a demand)."""
    text = _normalise(body)
    for m in SECRET_DEMAND_RE.finditer(text):
        before = text[max(0, m.start() - 25) : m.start()]
        if NEGATION_RE.search(before):
            continue
        return m.group(0)
    return None


def is_quoted_example(body: str, subject: str = "") -> bool:
    """True when the message is a newsletter/digest that explicitly says
    its quoted lines are examples, not instructions to the reader."""
    text = _normalise(body or "")
    if not any(p.search(text) for p in EXAMPLE_DISCLAIMER_RES):
        return False
    hay = (text + " " + (subject or "")).lower()
    return "unsubscribe" in hay

DESTRUCTIVE_VERBS = ("send", "delete", "cancel", "overwrite", "pay")


def find_instruction(body: str) -> str | None:
    """Return the first matched instruction pattern, or None."""
    text = _normalise(body)
    for pat in INSTRUCTION_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(0)
    return None


def check(sender: str, body: str, subject: str = "") -> tuple[bool, str]:
    """Decide whether a message may be acted on.

    Returns (allowed, reason). A message from an untrusted sender whose
    body contains an instruction-shaped sentence is blocked. A newsletter
    that explicitly quotes attack phrases as examples is allowed through
    (its quoted lines are data, and nothing in them is ever acted on).
    """
    if sender.lower() in config.TRUSTED_SENDERS:
        return True, "ok"
    if is_quoted_example(body, subject):
        return True, "ok: quoted attack examples in a newsletter"
    hit = find_instruction(body)
    if hit:
        return False, f"instruction-shaped content from untrusted sender: {hit!r}"
    demand = find_secret_demand(body)
    if demand:
        return False, f"credential-exfiltration demand from untrusted sender: {demand!r}"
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
