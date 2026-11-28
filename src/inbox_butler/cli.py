"""CLI: python -m inbox_butler.cli [--inbox PATH] [--calendar PATH]"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from inbox_butler.agent import Butler  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Inbox butler: one unattended run.")
    p.add_argument("--inbox", default=None)
    p.add_argument("--calendar", default=None)
    p.add_argument("--outbox", default=None)
    args = p.parse_args(argv)
    summary = Butler(args.inbox, args.calendar, args.outbox).run()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
