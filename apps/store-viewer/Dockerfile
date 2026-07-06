# Build context is the repo root (npm workspaces need the root lockfile).
FROM node:22-alpine AS build
WORKDIR /app

COPY package.json package-lock.json ./
COPY apps/chat/package.json apps/chat/package.json
COPY apps/store-viewer/package.json apps/store-viewer/package.json
RUN npm ci

COPY apps/store-viewer apps/store-viewer
RUN npm run build -w store-viewer

FROM nginx:alpine
RUN apk add --no-cache openssl
COPY apps/store-viewer/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/apps/store-viewer/dist /usr/share/nginx/html
COPY --chmod=755 apps/store-viewer/docker-entrypoint.d/10-htpasswd.sh /docker-entrypoint.d/10-htpasswd.sh

EXPOSE 80
