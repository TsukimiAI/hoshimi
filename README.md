# hoshimi

Observability backend for the Hoshi desktop agent. Ingests on-device runtime events, reconstructs each turn as a trace, and alerts on usage, crashes, and empty retrieval.

Python。接收与消费分开，Kafka 缓冲，Postgres 存储。

```bash
docker compose up -d
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
# 填两把不同的密钥后
set -a && source .env && set +a
pnpm --dir web install --ignore-workspace
pnpm --dir web build
hoshimi-ingest
hoshimi-worker
```

接收 `POST /`，查询在 worker 的 `/v1/*`。页面是 worker 的 `/` 与 `/traces/:traceId`。改界面后在 `web` 里执行 `pnpm build`。
