CREATE TABLE IF NOT EXISTS agent_runs(
  run_id text PRIMARY KEY,
  status text NOT NULL,
  account_id text NOT NULL,
  correlation_id text NOT NULL,
  idempotency_key text UNIQUE,
  payload jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS agent_events(
  event_id text PRIMARY KEY,
  run_id text NOT NULL REFERENCES agent_runs(run_id) ON DELETE CASCADE,
  sequence_no bigint NOT NULL,
  event_type text NOT NULL,
  source text NOT NULL,
  payload jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(run_id,sequence_no)
);
CREATE INDEX IF NOT EXISTS ix_agent_runs_status_created ON agent_runs(status,created_at DESC);
CREATE INDEX IF NOT EXISTS ix_agent_events_run_seq ON agent_events(run_id,sequence_no);
