#!/usr/bin/env bash
# Startet die Timeline-App auf einem lokalen HTTP-Server (Linux/macOS).
# Nutzung: ./start-server.sh [Port]   (Default: 8033)
set -euo pipefail

PORT="${1:-8033}"
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "Python nicht gefunden. Bitte python3 installieren." >&2
  exit 1
fi

URL="http://localhost:${PORT}/"
echo "Timeline-App: ${URL}  (Strg+C beendet den Server)"
if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 || true
elif command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 || true
fi

exec "$PY" -m http.server "$PORT"
