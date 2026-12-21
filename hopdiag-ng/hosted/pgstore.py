"""PostgreSQL storage. Blobs stay files named by SHA-256.

Connecting is fail-closed. If the server cannot be reached this module does not
open SQLite instead. It was not executed against PostgreSQL in the sandbox that
added it: starting an embedded server failed (chown was rejected, su could not
drop privileges, and Postgres will not run as root).
"""

from __future__ import annotations

import os

from store import StoreError


class PostgresUnavailable(StoreError):
    def __init__(self, message):
        super().__init__(message, 503)


SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.postgres.sql")

INSERT_EVIDENCE = """
INSERT INTO evidence (
  id, sha256, filename, size, transport, evidence_class, class_is_operator_label,
  clocks_json, manifest_json, contributor, owner_id, created
) VALUES (
  %(id)s, %(sha256)s, %(filename)s, %(size)s, %(transport)s, %(evidence_class)s, true,
  %(clocks_json)s::jsonb, %(manifest_json)s::jsonb, %(contributor)s, %(owner_id)s, %(created)s
)
"""


def probe(url, connect_timeout=3):
    """Open and close one connection. Never creates a SQLite file."""
    try:
        import psycopg
    except ImportError as exc:
        raise PostgresUnavailable(
            "psycopg is not installed. PostgreSQL was not contacted and SQLite was not used as a substitute."
        ) from exc
    try:
        conn = psycopg.connect(url, connect_timeout=connect_timeout)
    except Exception as exc:
        raise PostgresUnavailable(
            "PostgreSQL is not reachable (%s). Nothing was stored and SQLite was not used as a substitute."
            % exc
        ) from exc
    conn.close()
    return True


def apply_schema(conn):
    script = open(SCHEMA, encoding="utf-8").read()
    with conn.cursor() as cur:
        cur.execute(script)
    conn.commit()


def remember_blob(conn, digest, size, created):
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO blobs (sha256, size, created) VALUES (%s, %s, %s)
               ON CONFLICT (sha256) DO NOTHING""",
            (digest, size, created),
        )
    conn.commit()


def insert_submission(conn, item):
    """Always inserts a provenance row. Does not merge submissions that share a hash."""
    with conn.cursor() as cur:
        cur.execute(INSERT_EVIDENCE, item)
    conn.commit()
