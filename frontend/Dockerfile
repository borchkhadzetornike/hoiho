# syntax=docker/dockerfile:1.7

# -------- Stage 1: builder --------
FROM node:22-alpine AS builder

ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

# Corepack reads package.json's `packageManager` field to fetch the exact pnpm version.
RUN corepack enable pnpm

# Install deps first for a cacheable layer.
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# Build.
COPY . .
RUN pnpm build


# -------- Stage 2: runtime --------
FROM node:22-alpine AS runtime

ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

RUN corepack enable pnpm

# Production-only deps.
COPY --from=builder /app/package.json /app/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile --prod

# Built artefacts.
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/next.config.ts ./

EXPOSE 3000

HEALTHCHECK --interval=10s --timeout=3s --retries=5 --start-period=15s \
  CMD wget -qO- http://localhost:3000/api/health || exit 1

CMD ["pnpm", "start"]
