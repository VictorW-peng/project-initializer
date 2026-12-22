#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
services=(@SERVICES@)
if [[ $# -gt 2 || ! ${2-local} =~ ^(local|test)$ || (${1-} == stop && $# -ne 1) ]]; then
    echo 'Usage: bash scripts/dev.sh start [local|test] | stop' >&2
    exit 2
fi
case "${1-}" in
    start)
        for directory in "${services[@]}"; do
            (cd "$root/$directory" && bash ./start.sh "${2-local}")
        done
        ;;
    stop)
        for ((i=${#services[@]}-1; i>=0; --i)); do
            (cd "$root/${services[i]}" && bash ./stop.sh)
        done
        ;;
    *)
        echo 'Usage: bash scripts/dev.sh start [local|test] | stop' >&2
        exit 2
        ;;
esac
