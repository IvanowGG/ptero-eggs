#!/bin/ash
# shellcheck shell=sh
# Caddy static website install script (runs in ghcr.io/pterodactyl/installers:alpine).
# Downloads the Caddy binary for this CPU, writes a Caddyfile that listens on
# the allocated port, and optionally clones the site from git.
set -eu

apk add --no-cache curl git >/dev/null

CADDY_VERSION="${CADDY_VERSION:-latest}"
GIT_ADDRESS="${GIT_ADDRESS:-}"
BRANCH="${BRANCH:-}"

mkdir -p /mnt/server
cd /mnt/server

case "$(uname -m)" in
    x86_64) ARCH=amd64 ;;
    aarch64) ARCH=arm64 ;;
    *) echo "Unsupported architecture $(uname -m)" >&2; exit 1 ;;
esac

if [ "$CADDY_VERSION" = "latest" ]; then
    CADDY_VERSION=$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/caddyserver/caddy/releases/latest | sed 's#.*/tag/v##')
fi
CADDY_VERSION="${CADDY_VERSION#v}"
echo "Installing Caddy ${CADDY_VERSION} (${ARCH})"

curl -fsSL -o caddy.tar.gz \
    "https://github.com/caddyserver/caddy/releases/download/v${CADDY_VERSION}/caddy_${CADDY_VERSION}_linux_${ARCH}.tar.gz"
tar -xzf caddy.tar.gz caddy
rm caddy.tar.gz
chmod +x caddy

if [ -n "$GIT_ADDRESS" ] && [ ! -d public ]; then
    if [ -n "$BRANCH" ]; then
        git clone --depth 1 --single-branch --branch "$BRANCH" "$GIT_ADDRESS" public
    else
        git clone --depth 1 "$GIT_ADDRESS" public
    fi
elif [ ! -d public ]; then
    mkdir -p public
    cat > public/index.html <<'EOF'
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>It works</title>
  <style>
    body { margin: 0; min-height: 100vh; display: grid; place-items: center;
           font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; }
    main { text-align: center; } h1 { font-size: 2.5rem; margin: 0 0 .5rem; }
    code { background: #1e293b; padding: .2rem .4rem; border-radius: .3rem; }
  </style>
</head>
<body><main><h1>Your site is live</h1><p>Upload files to <code>public/</code> in the panel file manager.</p></main></body>
</html>
EOF
fi

if [ ! -f Caddyfile ]; then
    # {$SERVER_PORT} is read by Caddy from the environment at start, so the
    # Caddyfile keeps working if the allocation changes.
    cat > Caddyfile <<'EOF'
{
	admin off
	auto_https off
	persist_config off
}

:{$SERVER_PORT} {
	root * /home/container/public
	encode zstd gzip
	file_server
	log {
		output stdout
		format console
	}
}
EOF
fi

chown -R 988:988 /mnt/server 2>/dev/null || true
echo "Install complete"
