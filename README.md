# hoshimi

Observability backend for the Hoshi desktop agent. Ingests on-device runtime events, reconstructs each turn as a trace, and alerts on usage, crashes, and empty retrieval.

Python。接收与消费分开，Kafka 缓冲，Postgres 存储。
