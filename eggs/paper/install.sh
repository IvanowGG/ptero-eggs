#!/bin/ash
# shellcheck shell=sh
# Paper install script (runs in ghcr.io/pterodactyl/installers:alpine as root).
# Downloads the requested Paper build from the PaperMC Fill API (v3),
# verifies its SHA-256 and accepts the EULA if the user agreed to it.
set -eu

apk add --no-cache curl jq >/dev/null

API="https://fill.papermc.io/v3/projects/paper"
UA="ptero-eggs/1.0 (+https://github.com/IvanowGG/ptero-eggs)"
MINECRAFT_VERSION="${MINECRAFT_VERSION:-latest}"
BUILD_NUMBER="${BUILD_NUMBER:-latest}"
SERVER_JARFILE="${SERVER_JARFILE:-server.jar}"

mkdir -p /mnt/server
cd /mnt/server

api() { curl -fsSL -A "$UA" "$1"; }

if [ "$MINECRAFT_VERSION" = "latest" ]; then
    # Versions are listed newest first; skip pre-releases and release candidates.
    MINECRAFT_VERSION=$(api "$API" | jq -r '[.versions[][] | select(test("^[0-9]+(\\.[0-9]+)*$"))] | first')
fi
echo "Minecraft version: ${MINECRAFT_VERSION}"

if [ "$BUILD_NUMBER" = "latest" ]; then
    build_json=$(api "$API/versions/${MINECRAFT_VERSION}/builds/latest")
else
    build_json=$(api "$API/versions/${MINECRAFT_VERSION}/builds/${BUILD_NUMBER}")
fi

url=$(printf '%s' "$build_json" | jq -r '.downloads["server:default"].url')
sha=$(printf '%s' "$build_json" | jq -r '.downloads["server:default"].checksums.sha256')
build=$(printf '%s' "$build_json" | jq -r '.id')
if [ -z "$url" ] || [ "$url" = "null" ]; then
    echo "Could not find Paper ${MINECRAFT_VERSION} build ${BUILD_NUMBER}." >&2
    exit 1
fi

echo "Downloading Paper ${MINECRAFT_VERSION} build ${build}"
[ -f "$SERVER_JARFILE" ] && mv "$SERVER_JARFILE" "${SERVER_JARFILE}.old"
curl -fsSL -A "$UA" -o "$SERVER_JARFILE" "$url"
echo "${sha}  ${SERVER_JARFILE}" | sha256sum -c -

if [ ! -f server.properties ]; then
    # Wings rewrites server-ip/server-port from the allocation on every boot.
    printf 'server-ip=0.0.0.0\nserver-port=%s\nmotd=A Paper server\n' "${SERVER_PORT:-25565}" > server.properties
fi

if [ "${EULA:-false}" = "true" ] || [ "${EULA:-0}" = "1" ]; then
    echo "eula=true" > eula.txt
    echo "EULA accepted"
fi

# Wings chowns after install too; doing it here keeps standalone runs working.
chown -R 988:988 /mnt/server 2>/dev/null || true
echo "Install complete"
