#!/bin/sh
set -e

if [ -z "$CHAT_AUTH_USER" ] || [ -z "$CHAT_AUTH_PASSWORD" ]; then
    echo "entrypoint: CHAT_AUTH_USER and CHAT_AUTH_PASSWORD must both be set" >&2
    exit 1
fi

HASH=$(caddy hash-password --plaintext "$CHAT_AUTH_PASSWORD")
sed "s|__AUTH_USER__|$CHAT_AUTH_USER|; s|__AUTH_HASH__|$HASH|" /etc/caddy/Caddyfile.template > /etc/caddy/Caddyfile

exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
