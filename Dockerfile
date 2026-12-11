FROM node:22-bookworm-slim AS web
WORKDIR /repo/web
RUN corepack enable && corepack prepare pnpm@9.15.9 --activate
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN mkdir -p /repo/src/hoshimi && pnpm build

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml README.md ./
COPY src ./src
COPY --from=web /repo/src/hoshimi/static ./src/hoshimi/static
RUN pip install --no-cache-dir .
