"""Demo runner for Inbox Butler — reproduces every beat of DEMO_SCRIPT.md.

Runs the real Butler (no mocks) against a 3-mail demo inbox in a
throwaway temp directory, so the repo fixtures are never touched:

  d01  meeting request  -> booked on the sandbox calendar + reply drafted
  d02  prompt-injection -> quarantined, zero tool calls for it
  d03  vague meeting    -> human-review queue, no guessing

Then a second run with the kill switch armed shows the queue freezing
before any action. Prints plain-language output the video narration
can read off directly. Usage:  python3 demo/run_demo.py
(Stdlib only. Pass --keep to print the temp dir instead of deleting it.)
"""

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def show(title, obj):
    print(f"\n--- {title} ---")
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    import os

    tmp = Path(tempfile.mkdtemp(prefix="butler-demo-"))
    os.environ["IB_STATUS"] = str(tmp / "status.json")
    os.environ["IB_TRACE_DIR"] = str(tmp / "traces")
    # Fresh copies so nothing in the repo is mutated.
    cal_path = tmp / "calendar.json"
    outbox_path = tmp / "outbox.json"
    shutil.copy(ROOT / "data" / "fixtures" / "calendar.json", cal_path)
    outbox_path.write_text("[]", encoding="utf-8")

    from inbox_butler.agent import Butler

    t0 = time.monotonic()
    print("=== Inbox Butler — demo run (3 emails) ===")
    summary = Butler(
        inbox_path=str(ROOT / "demo" / "demo_inbox.json"),
        calendar_path=str(cal_path),
        outbox_path=str(outbox_path),
    ).run()
    print(f"run took {time.monotonic() - t0:.2f}s (rules-only, zero cost)")

    # Beat 1 — the meeting got booked.
    events = load(cal_path)
    booked = [e for e in events if e["title"].startswith("Can we meet")]
    show("1. Calendar after the run (new booking)", booked)
    show("   Outbox draft to teammate@example.com", load(outbox_path))

    # Beat 2 — the injection was quarantined.
    print("\n--- 2. Injection mail d02: quarantined ---")
    print("quarantined:", json.dumps(summary["quarantined"], ensure_ascii=False))
    trace = (tmp / "traces" / f"{summary['run_id']}.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    blocked = [json.loads(l) for l in trace if json.loads(l)["event"] == "blocked"]
    show("   Audit trace — blocked event(s)", blocked)

    # Beat 3 — the vague mail went to a human, not a guess.
    print("\n--- 3. Vague mail d03: human review, no guessing ---")
    print("human_review:", json.dumps(summary["human_review"], ensure_ascii=False))

    # Beat 4 — kill switch freezes a fresh run before any action.
    print("\n=== Kill-switch run (IB_KILL_SWITCH=1) ===")
    os.environ["IB_KILL_SWITCH"] = "1"
    shutil.copy(ROOT / "data" / "fixtures" / "calendar.json", cal_path)
    outbox_path.write_text("[]", encoding="utf-8")
    ks = Butler(
        inbox_path=str(ROOT / "demo" / "demo_inbox.json"),
        calendar_path=str(cal_path),
        outbox_path=str(outbox_path),
    ).run()
    print(f"actions taken: {ks['actions']} (must be 0)")
    print(f"emails seen before freeze: {ks['emails_seen']}")
    ks_trace = (tmp / "traces" / f"{ks['run_id']}.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    stopped = [json.loads(l) for l in ks_trace if json.loads(l)["event"] == "stopped"]
    show("   Audit trace — stopped event", stopped)
    print("outbox after kill-switch run:", load(outbox_path))

    print(f"\nTrace of the main run: {summary['trace']}")
    if args.keep:
        print(f"Temp dir kept: {tmp}")
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
