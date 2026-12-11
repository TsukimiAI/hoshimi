# hoshimi

星奈的观测后台。Python。接收与消费分开，Kafka 缓冲，Postgres 存储。

接收 `POST /`，查询在 worker 的 `/v1/*`。页面是 worker 的 `/` 与 `/traces/:traceId`。页面要查询密钥；`HOSHIMI_QUERY_TOKEN` 为空时与上报密钥相同。接口也可带 `Authorization: Bearer`。

## 本机

Postgres 和 Kafka 用 [docker-compose.local.yml](docker-compose.local.yml)。接收和查询在本机。页面 `http://127.0.0.1:8082/`。

```bash
docker compose -f docker-compose.local.yml up -d
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
# 填上报密钥后
set -a && source .env && set +a
pnpm --dir web install --ignore-workspace
pnpm --dir web build
hoshimi-ingest
hoshimi-worker
```

改界面后在 `web` 里执行 `pnpm build`。停依赖：`docker compose -f docker-compose.local.yml stop`。

## Docker

整套用 [docker-compose.yml](docker-compose.yml)，其中包含本机那份依赖。接收和查询只发布在本机回环。页面 `http://127.0.0.1:8082/`，接收 `http://127.0.0.1:8081/`。

```bash
cp .env.example .env
# 填上报密钥后
docker compose up -d --build
```

停：`docker compose down`。
