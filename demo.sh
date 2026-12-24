#!/usr/bin/env bash
# Launch the live classroom demo (camera / video / dataset).
# Usage:  ./demo.sh                 # starts in dataset mode
#         ./demo.sh --start camera  # start on the webcam
#         ./demo.sh --no-cloud      # don't drive the ESP32 LED (offline)
# Any extra args are passed straight to server/demo.py.
set -e
cd "$(dirname "$0")/server"
PY=./.venv/bin/python
[ -x "$PY" ] || PY=python3
exec "$PY" demo.py "$@"
