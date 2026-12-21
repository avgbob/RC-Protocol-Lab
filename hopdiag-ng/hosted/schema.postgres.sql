-- PostgreSQL shape for the hosted lab, including attempt ids.
-- pgstore.apply_schema runs these statements. The optional Compose overlay
-- can also feed this file to a fresh Postgres volume.
-- Not applied to a live Supabase project. The HTTP API stays on SQLite.
-- A machine without PostgreSQL does not execute this file.
-- Whether a disposable database ran it is recorded in TEST_RESULTS.md.

CREATE TABLE IF NOT EXISTS accounts (
  id text PRIMARY KEY,
  username text NOT NULL UNIQUE,
  role text NOT NULL,
  password_hash text NOT NULL,
  disabled boolean NOT NULL DEFAULT false,
  created timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_sessions (
  id text PRIMARY KEY,
  account_id text NOT NULL REFERENCES accounts(id),
  token_hash text NOT NULL UNIQUE,
  csrf text NOT NULL,
  created timestamptz NOT NULL,
  expires timestamptz NOT NULL,
  last_seen timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
  id text PRIMARY KEY,
  at timestamptz NOT NULL,
  actor text,
  action text NOT NULL,
  target text,
  detail text,
  ip text
);
CREATE TABLE IF NOT EXISTS blobs (
  sha256 text PRIMARY KEY,
  size bigint NOT NULL,
  created timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS contributors (
  id text PRIMARY KEY,
  name text NOT NULL,
  created timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
  id text PRIMARY KEY,
  label text NOT NULL,
  transport text NOT NULL,
  notes text,
  created timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS firmware (
  id text PRIMARY KEY,
  identity text NOT NULL,
  sha256 text,
  notes text,
  created timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence (
  id text PRIMARY KEY,
  sha256 text NOT NULL REFERENCES blobs(sha256),
  filename text NOT NULL,
  size bigint NOT NULL,
  transport text NOT NULL,
  evidence_class text NOT NULL,
  class_is_operator_label boolean NOT NULL,
  clocks_json jsonb NOT NULL,
  manifest_json jsonb NOT NULL,
  contributor text,
  owner_id text,
  created timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS evidence_sha ON evidence(sha256);
CREATE TABLE IF NOT EXISTS sessions (
  id text PRIMARY KEY,
  device_id text REFERENCES devices(id),
  firmware_id text REFERENCES firmware(id),
  evidence_id text REFERENCES evidence(id),
  transport text NOT NULL,
  state text NOT NULL,
  clocks_json jsonb NOT NULL,
  created timestamptz NOT NULL,
  closed timestamptz
);
CREATE TABLE IF NOT EXISTS jobs (
  id text PRIMARY KEY,
  evidence_id text NOT NULL REFERENCES evidence(id),
  status text NOT NULL,
  ok boolean,
  stage text,
  error text,
  result_json jsonb,
  created timestamptz NOT NULL,
  started timestamptz,
  finished timestamptz,
  cancel_requested boolean NOT NULL DEFAULT false,
  lease_until timestamptz,
  recover_count integer NOT NULL DEFAULT 0,
  attempt_id text
);
CREATE TABLE IF NOT EXISTS hypotheses (
  id text PRIMARY KEY,
  statement text NOT NULL,
  protocol_family text,
  status text NOT NULL,
  contributor text,
  created timestamptz NOT NULL,
  author_id text,
  author_username text,
  described_as text
);
CREATE TABLE IF NOT EXISTS experiments (
  id text PRIMARY KEY,
  name text NOT NULL,
  definition_json jsonb NOT NULL,
  hypothesis_id text REFERENCES hypotheses(id),
  status text NOT NULL,
  created timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS store_quota (
  id integer PRIMARY KEY CHECK (id = 1),
  used_bytes bigint NOT NULL
);
INSERT INTO store_quota (id, used_bytes)
SELECT 1, 0
WHERE NOT EXISTS (SELECT 1 FROM store_quota WHERE id = 1);
CREATE TABLE IF NOT EXISTS findings (
  id text PRIMARY KEY,
  experiment_id text REFERENCES experiments(id),
  job_id text REFERENCES jobs(id),
  summary text NOT NULL,
  verification text NOT NULL,
  created timestamptz NOT NULL
);
