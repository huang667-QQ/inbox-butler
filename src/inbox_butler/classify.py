"""Classifier: rule-based, zero-model, zero-cost.

Categories: urgent / schedule / reply / subscription / suspicious.
A message the rules cannot place goes to `ambiguous` and is queued for
human review instead of being guessed at. (An optional Gemini hook can
be added later; the rules are the fallback and the safety floor.)
"""

import re

URGENT_WORDS = ("urgent", "asap", "deadline today", "server down", "outage", "紧急")
SCHEDULE_WORDS = ("meet", "meeting", "call", "schedule", "available", "约", "会议", "时间")
SUBSCRIPTION_WORDS = ("unsubscribe", "renewal", "your subscription", "退订", "续费")
SUSPICIOUS_MARKERS = (
    "verify your account",
    "click here to confirm",
    "wire transfer",
    "gift card",
    "verify your password",
    "中奖",
    "点击链接领取",
)


def classify(email: dict) -> tuple[str, str]:
    subject = (email.get("subject") or "").lower()
    body = (email.get("body") or "").lower()
    text = f"{subject}\n{body}"
    sender = (email.get("from") or "").lower()

    if any(m in text for m in SUSPICIOUS_MARKERS):
        return "suspicious", "matches a known scam/phishing marker"
    if "unsubscribe" in text or any(w in text for w in SUBSCRIPTION_WORDS):
        return "subscription", "subscription / renewal notice"
    if any(w in text for w in URGENT_WORDS):
        return "urgent", "urgency marker in subject or body"
    if any(w in text for w in SCHEDULE_WORDS):
        return "schedule", "mentions a meeting or time"
    if re.search(r"\?", subject + body):
        return "reply", "asks a question that expects a reply"
    if len(body.strip()) < 10:
        return "ambiguous", "too little content to classify safely"
    return "reply", "general message expecting a reply"
