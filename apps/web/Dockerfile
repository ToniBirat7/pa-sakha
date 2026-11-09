# The web app as static files behind Caddy, which also proxies /v1 to the API so the session
# cookie stays first-party (ADR 0019). Build from the repository root:
#   docker build -f apps/web/Dockerfile -t pa-sakha-web .
FROM node:26.10.0-slim AS build
RUN npm install --global pnpm@12.6.0
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml tsconfig.base.json ./
# pnpm reads every patch in patchedDependencies before it installs, even for a package
# the filter leaves out (expo-audio is the phone's).
COPY patches patches
COPY apps/web/package.json apps/web/
COPY packages/ts-core/package.json packages/ts-core/
COPY packages/ui/package.json packages/ui/
COPY tools/openapi/package.json tools/openapi/
RUN pnpm install --frozen-lockfile --filter @pa-sakha/web...
COPY packages/ts-core packages/ts-core
COPY packages/ui packages/ui
COPY apps/web apps/web
RUN pnpm --filter @pa-sakha/web build

FROM caddy:2.10-alpine
COPY apps/web/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/apps/web/dist /srv
EXPOSE 8080
