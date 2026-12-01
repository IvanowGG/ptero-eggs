#!/bin/bash
# Node.js app install script (runs in node:22-trixie-slim as root).
# Clones or updates the git repository and installs npm dependencies.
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

if [ -n "$GIT_ADDRESS" ]; then
    # Normalise the address and add credentials for private repositories.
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
else
    echo "No git repository given, creating a starter app"
    if [ ! -f package.json ]; then
        cat > package.json <<'EOF'
{
  "name": "pterodactyl-node-app",
  "version": "1.0.0",
  "private": true,
  "main": "index.js",
  "scripts": { "start": "node index.js" }
}
EOF
        cat > index.js <<'EOF'
const http = require("node:http");
const port = Number(process.env.SERVER_PORT || 3000);
http
  .createServer((req, res) => res.end("Hello from Pterodactyl!\n"))
  .listen(port, "0.0.0.0", () => console.log(`Listening on ${port}`));
EOF
    fi
fi

if [ -f package.json ]; then
    if [ -f package-lock.json ]; then
        npm ci --omit=dev --no-audit --no-fund
    else
        npm install --omit=dev --no-audit --no-fund
    fi
    if [ -n "${NODE_PACKAGES:-}" ]; then
        # shellcheck disable=SC2086 # word splitting is intended: space separated list
        npm install --no-audit --no-fund ${NODE_PACKAGES}
    fi
fi

chown -R 988:988 /mnt/server 2>/dev/null || true
echo "Install complete"
