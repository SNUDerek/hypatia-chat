#!/usr/bin/env bash
# Activate a selected model, restoring the previous CPU deployment on failure.
set -eu
cd "$(dirname "$0")/.."
compose=(docker compose)
if docker compose -f compose.yaml -f compose.tunnel.yaml ps --status running --services | grep -qx gateway; then
    compose+=(-f compose.yaml -f compose.tunnel.yaml)
fi
if "${compose[@]}" up -d --wait --wait-timeout 240 && env -u HYPATIA_TOKEN python3 scripts/check.py; then
    exit 0
fi
"${compose[@]}" logs --tail 25 llm
if test -f .env.previous; then
    echo "Activation failed. Restoring previous selection." >&2
    cp .env.previous .env
    "${compose[@]}" up -d --wait --wait-timeout 240
    env -u HYPATIA_TOKEN python3 scripts/check.py
fi
exit 1
