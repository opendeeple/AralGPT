#!/bin/sh
set -e

if [ -z "$AUTH_USER" ] || [ -z "$AUTH_PASSWORD" ]; then
    echo "entrypoint: AUTH_USER and AUTH_PASSWORD must both be set — refusing to start unprotected" >&2
    exit 1
fi

printf '%s:%s\n' "$AUTH_USER" "$(openssl passwd -apr1 "$AUTH_PASSWORD")" > /etc/nginx/.htpasswd
