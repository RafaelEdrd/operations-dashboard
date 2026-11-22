"""Deterministic sample data only. Never run against an existing database."""
from __future__ import annotations

import argparse
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .db import database

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
  id TEXT PRIMARY KEY,
  opened_at TEXT NOT NULL,
  first_response_at TEXT,
  resolved_at TEXT,
  due_at TEXT,
  status TEXT NOT NULL CHECK(status IN ('open','resolved','cancelled')),
  queue TEXT NOT NULL CHECK(queue IN ('commercial','support','billing')),
  assignee TEXT
);
CREATE INDEX IF NOT EXISTS idx_opened_at ON tickets(opened_at);
CREATE INDEX IF NOT EXISTS idx_queue ON tickets(queue);
CREATE TABLE IF NOT EXISTS ingestion (
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  accepted_count INTEGER NOT NULL,
  rejected_count INTEGER NOT NULL,
  duplicate_count INTEGER NOT NULL,
  sha256 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS metric_snapshots (
  id INTEGER PRIMARY KEY,
  recorded_at TEXT NOT NULL,
  period_start TEXT NOT NULL,
  period_end TEXT NOT NULL,
  queue TEXT NOT NULL,
  ingestion_id INTEGER NOT NULL REFERENCES ingestion(id),
  payload_json TEXT NOT NULL,
  payload_sha256 TEXT NOT NULL,
  UNIQUE (period_start, period_end, queue, ingestion_id)
);
CREATE TABLE IF NOT EXISTS ingestion_errors (
  ingestion_id INTEGER NOT NULL REFERENCES ingestion(id),
  line_number INTEGER NOT NULL,
  record_id TEXT NOT NULL,
  reason TEXT NOT NULL
);
"""


def ensure_schema(conn) -> None:
    """Install tables and migrate legacy demo files without discarding their tickets."""
    conn.executescript(SCHEMA)
    columns = {row['name'] for row in conn.execute('PRAGMA table_info(ingestion)')}
    if 'sha256' not in columns:
        conn.execute("ALTER TABLE ingestion ADD COLUMN sha256 TEXT NOT NULL DEFAULT ''")
    conn.execute('PRAGMA user_version=2')
    conn.commit()


def seed(path: Path, *, anchor: datetime | None = None, count: int = 180) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing database: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    anchor = anchor or datetime.now(UTC)
    rng = random.Random(2042)
    with database(path, readonly=False) as db:
        ensure_schema(db)
        for number in range(1, count + 1):
            opened = anchor - timedelta(days=rng.randrange(0, 88), hours=rng.randrange(1, 22))
            due = opened + timedelta(hours=2 + rng.randrange(1, 5))
            status = rng.choices(['resolved', 'open', 'cancelled'], [68, 25, 7])[0]
            responded = rng.random() < (0.87 if status == 'resolved' else 0.43)
            response = opened + timedelta(minutes=rng.randrange(5, 525)) if responded else None
            resolved = (opened + timedelta(hours=rng.randrange(8, 78))) if status == 'resolved' else None
            queue = rng.choice(['commercial', 'support', 'billing'])
            assignee = rng.choice(['team-a', 'team-b', 'team-c', None])
            db.execute(
                'INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (f'TKT-{number:04d}', opened.isoformat(), response.isoformat() if response else None,
                 resolved.isoformat() if resolved else None, due.isoformat(), status, queue, assignee),
            )
        db.execute('INSERT INTO ingestion (source, updated_at, accepted_count, rejected_count, duplicate_count) VALUES (?, ?, ?, ?, ?)',
                   ('synthetic-demo', anchor.isoformat(), count, 4, 3))
        db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description='Seed a new synthetic analytics dataset')
    parser.add_argument('--output', type=Path, default=Path('data/demo.sqlite'))
    args = parser.parse_args()
    seed(args.output)
    print(f'Created synthetic dataset: {args.output}')


if __name__ == '__main__':
    main()
