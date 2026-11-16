#!/bin/bash
# Double-click in Finder, or run ./start.command from a terminal.
set -eu
cd -- "$(dirname -- "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
if [ -x backend/.venv/bin/python ]; then
    exec backend/.venv/bin/python scripts/dev.py "$@"
fi
exec python3 scripts/dev.py "$@"
