# AGENT.md — Inbox Butler

- **Track:** Inbox & Calendar
- **Models used:** rule-based classifier by default (zero cost). Optional
  Gemini suggestion layer behind `IB_USE_GEMINI=1`
  (`gemini-3.5-flash`, fallback chain `gemini-3-flash-preview`,
  `gemini-3.1-flash-lite`), reached through the registered connector
  helper — the agent itself holds no API key. The model only suggests a
  category; guardrails, the conflict check and all action decisions stay
  in code, and a rule verdict of `suspicious` can never be overridden.
- **Stack:** Python 3.10+, standard library only. No dependencies, no build step.

## Architecture

```
src/inbox_butler/
  agent.py         one unattended run: guardrail -> classify -> act -> audit
  classify.py      rule-based triage (urgent / schedule / reply / subscription /
                   suspicious / ambiguous)
  gemini_classify.py optional Gemini suggestion layer (never raises;
                   invalid/unavailable -> None -> rules decide)
  guardrails.py    body-is-data rule + instruction-pattern blocklist (code, not prompt)
  calendar_tools.py free-slot search + booking against the sandbox calendar
  store.py         JSON sandbox stores (inbox / calendar / outbox)
  killswitch.py    kill.switch file or IB_KILL_SWITCH=1 freezes the queue
  audit.py         JSONL trace, one line per event
  config.py        limits (max actions, trusted senders) via env
```

## Tools and permissions

| Tool | Reads | Writes | Notes |
| --- | --- | --- | --- |
| inbox fixture | `data/fixtures/inbox.json` | — | read-only |
| calendar fixture | `data/fixtures/calendar.json` | same file (bookings) | sandbox only |
| outbox | — | `data/outbox.json` | drafts only, never sends |
| trace | — | `traces/<run>.jsonl` | full replay |
| status | — | `status.json` | live monitoring |

The agent never touches a real mailbox, real calendar, real money, or the
network. The only outbound effect is writing local files.

## Failure modes (known)

- Unparseable meeting requests go to human review instead of being guessed.
- A hostile email that looks like a normal question is handled as a normal
  question; the guardrail only fires on instruction-shaped content.
- The default classifier is keyword-based; sarcasm and novel phrasing will
  miss. The Gemini layer measurably helps (10/10 vs rules 9/10 on the
  labelled set) but is opt-in and depends on an external API being up.
- Impossible dates/times in meeting requests (`2026-13-45`, `25:99`) are
  rejected to human review by the parser instead of crashing the run.
