"""Own storage + read-only foreign access (doc 06 §2, integrity rule 5).

All foreign DBs (Hermes state.db, kanban.db, cron/executions.db, ...) MUST be
opened via open_ro(). The bridge writes ONLY to its own rocky-ops.sqlite3.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, ts TEXT NOT NULL, domain TEXT NOT NULL, kind TEXT NOT NULL,
  source TEXT NOT NULL, freshness TEXT NOT NULL, severity TEXT NOT NULL,
  subject TEXT, payload TEXT NOT NULL, reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_domain ON events(domain, ts);

-- Doc 06 specifies fts5(tool, operation, result) over events; those fields
-- live inside payload JSON, so Phase 0 creates an 'id+text' FTS table that
-- the Phase 4 event bus populates for kind=event envelopes.
CREATE VIRTUAL TABLE IF NOT EXISTS events_fts USING fts5(id UNINDEXED, text);

CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY, action TEXT NOT NULL, params TEXT NOT NULL, risk TEXT NOT NULL,
  requested_by TEXT, status TEXT NOT NULL DEFAULT 'pending',
  created_ts TEXT, decided_ts TEXT, decided_by TEXT, executed_ts TEXT
);

CREATE TABLE IF NOT EXISTS rollups (
  bucket_ts TEXT, domain TEXT, name TEXT, avg REAL, min REAL, max REAL, n INTEGER,
  PRIMARY KEY (bucket_ts, domain, name)
);

CREATE TABLE IF NOT EXISTS alerts (
  id TEXT PRIMARY KEY, ts TEXT, severity TEXT, title TEXT, detail TEXT,
  ack INTEGER DEFAULT 0, ack_ts TEXT, silenced_until TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY, ts TEXT, actor TEXT, action TEXT, params TEXT,
  approval_id TEXT, outcome TEXT, detail TEXT
);
"""


def init_db(path: Path) -> None:
    """Create/upgrade the bridge's own WAL database."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    try:
        con.execute("pragma journal_mode=WAL")
        con.executescript(SCHEMA)
        con.commit()
    finally:
        con.close()


def open_ro(path: Path) -> sqlite3.Connection:
    """Open a foreign DB strictly read-only (URI mode, short queries)."""
    return sqlite3.connect(
        "file:{}?mode=ro".format(path.as_posix()), uri=True, timeout=5)