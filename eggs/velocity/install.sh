#!/bin/ash
# shellcheck shell=sh
# Velocity install script (runs in ghcr.io/pterodactyl/installers:alpine as root).
# Downloads a Velocity build from the PaperMC Fill API (v3) and verifies it.
set -eu

apk add --no-cache curl jq >/dev/null

API="https://fill.papermc.io/v3/projects/velocity"
UA="ptero-eggs/1.0 (+https://github.com/IvanowGG/ptero-eggs)"
VELOCITY_VERSION="${VELOCITY_VERSION:-latest}"
SERVER_JARFILE="${SERVER_JARFILE:-velocity.jar}"

mkdir -p /mnt/server
cd /mnt/server

api() { curl -fsSL -A "$UA" "$1"; }

if [ "$VELOCITY_VERSION" = "latest" ]; then
    # Newest version that has a stable (non-SNAPSHOT) release.
    VELOCITY_VERSION=$(api "$API" | jq -r '[.versions[][] | select(contains("SNAPSHOT") | not)] | first')
fi
echo "Velocity version: ${VELOCITY_VERSION}"

build_json=$(api "$API/versions/${VELOCITY_VERSION}/builds/latest")
url=$(printf '%s' "$build_json" | jq -r '.downloads["server:default"].url')
sha=$(printf '%s' "$build_json" | jq -r '.downloads["server:default"].checksums.sha256')
if [ -z "$url" ] || [ "$url" = "null" ]; then
    echo "Could not find Velocity ${VELOCITY_VERSION}." >&2
    exit 1
fi

curl -fsSL -A "$UA" -o "$SERVER_JARFILE" "$url"
echo "${sha}  ${SERVER_JARFILE}" | sha256sum -c -

if [ ! -f velocity.toml ]; then
    # Minimal config; Velocity fills in every other key with defaults on first start.
    cat > velocity.toml <<EOF
config-version = "2.7"
bind = "0.0.0.0:${SERVER_PORT:-25577}"
motd = "<#09add3>A Velocity Server"
show-max-players = 500
online-mode = true
player-info-forwarding-mode = "modern"
forwarding-secret-file = "forwarding.secret"

[servers]
lobby = "127.0.0.1:30066"
try = ["lobby"]

[forced-hosts]
EOF
fi

if [ ! -f forwarding.secret ]; then
    # Random secret shared with backend Paper servers (paper-global.yml).
    head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24 > forwarding.secret
fi

# Wings chowns after install too; doing it here keeps standalone runs working.
chown -R 988:988 /mnt/server 2>/dev/null || true
echo "Install complete"
