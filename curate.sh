#!/usr/bin/env bash
# Open the grid curator to show/hide dataset images for the demo.
# Build the playlist first with:  ./demo.sh --scan
# Usage:  ./curate.sh            # 6-column grid
#         ./curate.sh --cols 8   # more columns
# Extra args pass through to server/curate.py.
set -e
cd "$(dirname "$0")/server"
PY=./.venv/bin/python
[ -x "$PY" ] || PY=python3
exec "$PY" curate.py "$@"
