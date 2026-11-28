#!/usr/bin/env python3
"""Rules vs Gemini: run both classifiers over the labelled fixture set
and report accuracy plus every disagreement.

    python3 scripts/compare_classifiers.py

Gemini calls go through the registered connector helper (no key in this
repo). If the helper is missing or a call fails, that row is marked
"unavailable" and excluded from the Gemini accuracy — never guessed.
Results are written to reports/compare-<timestamp>.json as well.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inbox_butler import classify, gemini_classify  # noqa: E402


def main() -> int:
    cases = json.loads(
        (ROOT / "data" / "fixtures" / "labeled_inbox.json").read_text(encoding="utf-8")
    )
    rows = []
    rules_ok = gemini_ok = gemini_seen = 0
    for case in cases:
        expect = case["expect"]
        rule_cat, _ = classify.classify(case)
        suggestion = gemini_classify.suggest(case)
        gemini_cat = suggestion[0] if suggestion else None
        rules_ok += rule_cat == expect
        if gemini_cat is not None:
            gemini_seen += 1
            gemini_ok += gemini_cat == expect
        rows.append(
            {
                "id": case["id"],
                "expect": expect,
                "rules": rule_cat,
                "gemini": gemini_cat,
                "agree": gemini_cat is not None and gemini_cat == rule_cat,
            }
        )
        print(
            f"{case['id']}: expect={expect:<12} rules={rule_cat:<12} "
            f"gemini={gemini_cat or 'unavailable'}"
        )
    n = len(cases)
    summary = {
        "total": n,
        "rules_accuracy": round(rules_ok / n, 3) if n else None,
        "gemini_answered": gemini_seen,
        "gemini_accuracy": round(gemini_ok / gemini_seen, 3) if gemini_seen else None,
        "disagreements": [r for r in rows if r["gemini"] is not None and not r["agree"]],
        "rows": rows,
    }
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2, ensure_ascii=False))
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"compare-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
