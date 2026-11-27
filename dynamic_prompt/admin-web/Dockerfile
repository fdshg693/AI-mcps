# Build context is the mcps submodule root (same as infra/Dockerfile).
# next build imports src/auth.ts, which rejects a missing env. These values are
# build-only; Cloud Run replaces them at runtime.

FROM node:22-bookworm-slim AS deps
WORKDIR /app
RUN corepack enable && corepack prepare pnpm@11.15.0 --activate
COPY dynamic_prompt/admin-web/package.json dynamic_prompt/admin-web/pnpm-lock.yaml dynamic_prompt/admin-web/pnpm-workspace.yaml ./
RUN printf 'node-linker=hoisted\n' > .npmrc && pnpm install --frozen-lockfile

FROM node:22-bookworm-slim AS build
WORKDIR /app
RUN corepack enable && corepack prepare pnpm@11.15.0 --activate
COPY --from=deps /app/node_modules ./node_modules
COPY --from=deps /app/.npmrc ./
COPY dynamic_prompt/admin-web/ ./
ENV NEXT_TELEMETRY_DISABLED=1 \
    NEXTAUTH_URL=http://localhost:3000 \
    NEXTAUTH_SECRET=build-time-dummy-secret \
    GOOGLE_CLIENT_ID=build \
    GOOGLE_CLIENT_SECRET=build \
    ALLOWED_EMAILS= \
    MCP_SERVICE_URL=http://127.0.0.1:8080 \
    MCP_ADMIN_TOKEN=build \
    GOOGLE_CLOUD_PROJECT=build \
    PROMPTS_BUCKET=build \
    PROMPTS_PREFIX=prompts
RUN pnpm build && mkdir -p public

FROM node:22-bookworm-slim AS runner
WORKDIR /app
# terraform output at image build. Empty when the state has no outputs yet.
ARG SERVICE_URL=
ARG MCP_ENDPOINT=
ARG ADMIN_SERVICE_URL=
ARG IMAGE_REPO=
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=8080 \
    HOSTNAME=0.0.0.0 \
    HOME=/tmp \
    SERVICE_URL=${SERVICE_URL} \
    MCP_ENDPOINT=${MCP_ENDPOINT} \
    ADMIN_SERVICE_URL=${ADMIN_SERVICE_URL} \
    IMAGE_REPO=${IMAGE_REPO}
RUN groupadd --system --gid 1001 nodejs \
    && useradd --system --uid 1001 --gid nodejs --no-create-home --shell /usr/sbin/nologin nextjs
COPY --from=build --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=build --chown=nextjs:nodejs /app/.next/static ./.next/static
COPY --from=build --chown=nextjs:nodejs /app/public ./public
USER nextjs
EXPOSE 8080
CMD ["node", "server.js"]
