ALTER TABLE events RENAME TO events_legacy;
ALTER TABLE events_legacy DROP CONSTRAINT events_pkey;
DROP INDEX events_device_at;
DROP INDEX events_name_at;
DROP INDEX events_trace;
DROP INDEX events_version_at;
DROP INDEX events_at;

CREATE TABLE events (
  id text NOT NULL,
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
  props jsonb NOT NULL,
  PRIMARY KEY (id, at)
) PARTITION BY RANGE (at);

DO $$
DECLARE
  start_month timestamptz;
  end_month timestamptz;
  cursor_month timestamptz;
  upper_month timestamptz;
  part_name text;
BEGIN
  SELECT min((date_trunc('month', at AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')),
         max((date_trunc('month', at AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'))
    INTO start_month, end_month
    FROM events_legacy;

  start_month := LEAST(
    COALESCE(start_month, (date_trunc('month', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')),
    (date_trunc('month', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')
  );
  end_month := GREATEST(
    COALESCE(end_month, (date_trunc('month', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')),
    (date_trunc('month', (now() AT TIME ZONE 'UTC') + interval '1 month') AT TIME ZONE 'UTC')
  );

  cursor_month := start_month;
  WHILE cursor_month <= end_month LOOP
    upper_month := (date_trunc('month', (cursor_month AT TIME ZONE 'UTC') + interval '1 month') AT TIME ZONE 'UTC');
    part_name := 'events_' || to_char(cursor_month AT TIME ZONE 'UTC', 'YYYYMM');
    EXECUTE format(
      'CREATE TABLE %I PARTITION OF events FOR VALUES FROM (%L) TO (%L)',
      part_name, cursor_month, upper_month
    );
    cursor_month := upper_month;
  END LOOP;
END $$;

INSERT INTO events (
  id, at, received_at, device_id, app_version, os, arch, locale, name, trace_id, session_id, props
)
SELECT id, at, received_at, device_id, app_version, os, arch, locale, name, trace_id, session_id, props
FROM events_legacy;

DROP TABLE events_legacy;

CREATE INDEX events_device_at ON events (device_id, at);
CREATE INDEX events_name_at ON events (name, at);
CREATE INDEX events_trace ON events (trace_id);
CREATE INDEX events_version_at ON events (app_version, at);
CREATE INDEX events_at ON events (at);
