FROM caddy:2-alpine

COPY edge/Caddyfile /etc/caddy/Caddyfile.template
COPY --chmod=755 edge/entrypoint.sh /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
