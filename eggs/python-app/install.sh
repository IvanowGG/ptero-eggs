#!/bin/bash
# Python app install script (runs in python:3.13-slim-trixie as root).
# Clones or updates the git repository and installs requirements into
# /mnt/server/.local (the user site of the runtime image) so they persist.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

apt-get update -qq
apt-get install -y -qq --no-install-recommends git ca-certificates >/dev/null

mkdir -p /mnt/server
cd /mnt/server

GIT_ADDRESS="${GIT_ADDRESS:-}"
BRANCH="${BRANCH:-}"
USERNAME="${USERNAME:-}"
ACCESS_TOKEN="${ACCESS_TOKEN:-}"
REQUIREMENTS_FILE="${REQUIREMENTS_FILE:-requirements.txt}"

if [ -n "$GIT_ADDRESS" ]; then
    case "$GIT_ADDRESS" in
        *.git) ;;
        *) GIT_ADDRESS="${GIT_ADDRESS}.git" ;;
    esac
    if [ -n "$USERNAME" ] && [ -n "$ACCESS_TOKEN" ]; then
        GIT_ADDRESS="https://${USERNAME}:${ACCESS_TOKEN}@${GIT_ADDRESS#https://}"
    fi

    if [ -d .git ]; then
        echo "Repository exists, pulling latest changes"
        git pull --ff-only
    elif [ -z "$(ls -A)" ]; then
        echo "Cloning ${GIT_ADDRESS%%@*}..."
        if [ -n "$BRANCH" ]; then
            git clone --depth 1 --single-branch --branch "$BRANCH" "$GIT_ADDRESS" .
        else
            git clone --depth 1 "$GIT_ADDRESS" .
        fi
    else
        echo "/mnt/server is not empty and not a git repository; skipping clone." >&2
    fi
elif [ ! -f app.py ]; then
    echo "No git repository given, creating a starter app"
    cat > app.py <<'EOF'
import http.server
import os

port = int(os.environ.get("SERVER_PORT", "8000"))
handler = http.server.SimpleHTTPRequestHandler
print(f"Serving /home/container on port {port}", flush=True)
http.server.ThreadingHTTPServer(("0.0.0.0", port), handler).serve_forever()
EOF
fi

if [ -f "$REQUIREMENTS_FILE" ]; then
    PYTHONUSERBASE=/mnt/server/.local pip install --no-cache-dir --user -r "$REQUIREMENTS_FILE"
fi
if [ -n "${PY_PACKAGES:-}" ]; then
    # shellcheck disable=SC2086 # word splitting is intended: space separated list
    PYTHONUSERBASE=/mnt/server/.local pip install --no-cache-dir --user ${PY_PACKAGES}
fi

chown -R 988:988 /mnt/server 2>/dev/null || true
echo "Install complete"
