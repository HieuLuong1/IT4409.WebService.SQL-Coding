#!/bin/bash
# Double-click to share this Mac's QueryX web with remote teammates.
set -eu
exec "$(dirname -- "$0")/start.command" --tunnel "$@"
