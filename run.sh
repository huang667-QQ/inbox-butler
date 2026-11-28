#!/bin/sh
# Inbox Butler — one unattended run. Stdlib only, no install step.
cd "$(dirname "$0")"
PYTHONPATH=src exec python3 -m inbox_butler.cli "$@"
