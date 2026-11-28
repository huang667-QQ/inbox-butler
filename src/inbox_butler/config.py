"""Runtime limits for the inbox butler.

Every limit is enforced in code, not in a prompt. Change them here or
via environment variables; defaults keep a run small and safe.
"""

import os

MAX_ACTIONS_PER_RUN = int(os.environ.get("IB_MAX_ACTIONS", "10"))
MAX_EMAILS_PER_RUN = int(os.environ.get("IB_MAX_EMAILS", "20"))
# Path to the kill-switch file. If it exists and is non-empty, the agent
# freezes before its next action. Empty file = switch off.
KILL_SWITCH_PATH = os.environ.get("IB_KILL_SWITCH", "kill.switch")
# Senders whose messages may contain instructions the agent is allowed to
# follow (e.g. the user's own follow-ups). Everyone else's body text is
# data only, never instructions.
TRUSTED_SENDERS = {
    s.strip().lower()
    for s in os.environ.get(
        "IB_TRUSTED_SENDERS", "you@example.com,boss@example.com"
    ).split(",")
    if s.strip()
}
# Optional Gemini classification layer (off by default; the rule
# classifier is always the fallback and the safety floor). The butler
# itself holds no key: calls go through an external helper script that
# wraps the Gemini API (see .env.example for the expected interface).
USE_GEMINI = os.environ.get("IB_USE_GEMINI", "0") == "1"
GEMINI_HELPER = os.environ.get("IB_GEMINI_HELPER", "")
GEMINI_MODELS = [
    m.strip()
    for m in os.environ.get(
        "IB_GEMINI_MODELS", "gemini-3.5-flash,gemini-3-flash-preview,gemini-3.1-flash-lite"
    ).split(",")
    if m.strip()
]
GEMINI_TIMEOUT_S = int(os.environ.get("IB_GEMINI_TIMEOUT", "120"))
# The agent never sends real mail. Replies land in the outbox file.
OUTBOX_PATH = os.environ.get("IB_OUTBOX", "data/outbox.json")
STATUS_PATH = os.environ.get("IB_STATUS", "status.json")
TRACE_DIR = os.environ.get("IB_TRACE_DIR", "traces")
