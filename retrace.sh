#!/bin/sh
# One command for everything. First use sets up the virtual environment and browser.
#   ./retrace.sh          start the app, landing page and demo sites
#   ./retrace.sh bench    run the benchmark      ./retrace.sh --help    everything else
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/.ready ] || [ requirements.txt -nt .venv/.ready ]; then
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Retrace needs Python 3.10 or newer."; exit 1; }
  [ -d .venv ] || python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
  .venv/bin/playwright install chromium
  touch .venv/.ready
fi
[ $# -gt 0 ] || set -- serve
exec .venv/bin/python -m retrace "$@"
