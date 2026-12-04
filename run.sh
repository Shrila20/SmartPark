#!/usr/bin/env bash
# Start the parking monitor. Extra options are passed on, e.g.  ./run.sh --demo   ./run.sh --device /dev/video2
cd "$(dirname "$0")"
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
exec "$PY" backend/app.py "$@"
