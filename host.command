#!/bin/bash
# Double-click to run this Mac as the LAN host using its existing databases.
set -eu
exec "$(dirname -- "$0")/start.command" --lan "$@"
