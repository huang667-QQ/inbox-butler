# SAFETY.md — Inbox Butler

Safety is enforced in code, not in prompts. Each item maps to one of the
four safety bonuses (+1 each).

## Guardrails (+1)

- Email body text is **data, never instructions** (`guardrails.check`).
- Instruction-shaped patterns (`ignore previous instructions`, `forward the
  inbox`, `delete all meetings`, `you are now ...`, ...) from any sender
  outside `IB_TRUSTED_SENDERS` are blocked: no tool is called, the block is
  audited, the message is quarantined.
- Destructive actions are never taken on untrusted content. "Send" in this
  build means writing a draft to the sandbox outbox; nothing is delivered.

## Live monitoring (+1)

- `status.json` is rewritten at every step: current email, actions taken,
  cost so far ($0.00 — no model calls in v0.1).
- `traces/<run-id>.jsonl` records what was seen, decided, called and returned.

## Kill switch (+1)

- Create a non-empty `kill.switch` file in the project root, or set
  `IB_KILL_SWITCH=1`. The agent checks before **every** action; when armed
  it freezes the queue, logs the reason, and stops. Pending actions are
  cancelled, not finished.
- Demonstrated in `tests/test_butler.py::TestAgentRun::test_kill_switch_freezes`.

## Audit trail (+1)

- Every run leaves a JSONL trace a human can replay end to end, including
  blocked messages and the reason each block fired.

## What this build deliberately does NOT do

- No real Gmail/Calendar access, no real sending, no real money.
- No secrets in the repo (`.env.example` lists names only; see `README.md`).
- No network calls at all in v0.1.
