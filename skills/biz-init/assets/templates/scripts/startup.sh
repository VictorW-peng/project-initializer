#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tools=(python3.13 python3 python)
case "$OSTYPE" in msys*|cygwin*) tools=(python3.13 python python3) ;; esac
for tool in "${tools[@]}"; do
    if command -v "$tool" >/dev/null; then exec "$tool" -B -E -s startup.py @ACTION@ "$@"; fi
done
echo 'Python 3.13.x required. Use python3.13.' >&2
exit 2
