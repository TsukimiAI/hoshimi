CREATE TABLE IF NOT EXISTS events (
  id text PRIMARY KEY,
  at timestamptz NOT NULL,
  received_at timestamptz NOT NULL,
  device_id text NOT NULL,
  app_version text NOT NULL,
  os text NOT NULL,
  arch text NOT NULL,
  locale text NOT NULL,
  name text NOT NULL,
  trace_id text,
  session_id text,
  props jsonb NOT NULL
);

CREATE INDEX IF NOT EXISTS events_device_at ON events (device_id, at);
CREATE INDEX IF NOT EXISTS events_name_at ON events (name, at);
CREATE INDEX IF NOT EXISTS events_trace ON events (trace_id);
CREATE INDEX IF NOT EXISTS events_version_at ON events (app_version, at);
CREATE INDEX IF NOT EXISTS events_at ON events (at);

CREATE TABLE IF NOT EXISTS scenes (
  id text PRIMARY KEY,
  trace_id text,
  session_id text,
  device_id text NOT NULL,
  at timestamptz NOT NULL,
  purpose text,
  ok boolean,
  user_text text,
  reply text
);

CREATE INDEX IF NOT EXISTS scenes_trace ON scenes (trace_id);
CREATE INDEX IF NOT EXISTS scenes_at ON scenes (at);

CREATE TABLE IF NOT EXISTS replays (
  id text PRIMARY KEY,
  trace_id text,
  session_id text,
  device_id text NOT NULL,
  at timestamptz NOT NULL,
  kind text,
  tool text,
  source text,
  messages text,
  args text,
  output text,
  body_text text
);

CREATE INDEX IF NOT EXISTS replays_trace ON replays (trace_id);
CREATE INDEX IF NOT EXISTS replays_at ON replays (at);

CREATE TABLE IF NOT EXISTS device_days (
  device_id text NOT NULL,
  day date NOT NULL,
  first boolean NOT NULL DEFAULT false,
  PRIMARY KEY (device_id, day)
);

CREATE INDEX IF NOT EXISTS device_days_day ON device_days (day);

CREATE TABLE IF NOT EXISTS daily (
  day date NOT NULL,
  purpose text NOT NULL,
  model text NOT NULL,
  ok_count bigint NOT NULL DEFAULT 0,
  fail_count bigint NOT NULL DEFAULT 0,
  prompt_tokens bigint NOT NULL DEFAULT 0,
  completion_tokens bigint NOT NULL DEFAULT 0,
  cached_tokens bigint NOT NULL DEFAULT 0,
  PRIMARY KEY (day, purpose, model)
);

CREATE TABLE IF NOT EXISTS daily_versions (
  day date NOT NULL,
  device_id text NOT NULL,
  app_version text NOT NULL,
  PRIMARY KEY (day, device_id, app_version)
);

CREATE TABLE IF NOT EXISTS alert_sent (
  rule text NOT NULL,
  subject text NOT NULL,
  until timestamptz NOT NULL,
  PRIMARY KEY (rule, subject)
);

CREATE TABLE IF NOT EXISTS alert_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at timestamptz NOT NULL,
  rule text NOT NULL,
  subject text NOT NULL,
  payload jsonb NOT NULL
);

CREATE INDEX IF NOT EXISTS alert_log_at ON alert_log (at);

CREATE TABLE IF NOT EXISTS app_settings (
  id int PRIMARY KEY,
  body jsonb NOT NULL,
  CONSTRAINT app_settings_singleton CHECK (id = 1)
);
