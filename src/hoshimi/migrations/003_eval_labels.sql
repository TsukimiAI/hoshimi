CREATE TABLE IF NOT EXISTS eval_labels (
  id text PRIMARY KEY,
  trace_id text NOT NULL,
  kind text NOT NULL,
  text text NOT NULL,
  expect jsonb NOT NULL,
  corpus text,
  workspace text,
  doc_title text,
  doc_text text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS eval_labels_kind_text ON eval_labels (kind, text);
