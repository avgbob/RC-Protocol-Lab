-- PostgreSQL schema for the hosted lab.
-- Same model as the SQLite store. Compatible with Supabase Postgres.
-- Raw captures are files or objects named by SHA-256, not embedded in these rows.
-- This file was not applied to a running server in the environment that added it.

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
  sha256 text NOT NULL UNIQUE,
  filename text NOT NULL,
  size bigint NOT NULL,
  transport text NOT NULL,
  evidence_class text NOT NULL,
  class_is_operator_label boolean NOT NULL,
  clocks_json jsonb NOT NULL,
  manifest_json jsonb NOT NULL,
  contributor text,
  created timestamptz NOT NULL
);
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
  cancel_requested boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS hypotheses (
  id text PRIMARY KEY,
  statement text NOT NULL,
  protocol_family text,
  status text NOT NULL,
  contributor text,
  created timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS experiments (
  id text PRIMARY KEY,
  name text NOT NULL,
  definition_json jsonb NOT NULL,
  hypothesis_id text REFERENCES hypotheses(id),
  status text NOT NULL,
  created timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
  id text PRIMARY KEY,
  experiment_id text REFERENCES experiments(id),
  job_id text REFERENCES jobs(id),
  summary text NOT NULL,
  verification text NOT NULL,
  created timestamptz NOT NULL
);
