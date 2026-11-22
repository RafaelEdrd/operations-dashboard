"""Materialize a dated analytical snapshot without rewriting past observations."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path

from .db import database
from .metrics import overview
from .seed import ensure_schema

QUEUES = {'commercial', 'support', 'billing'}


def capture(path: Path, start: date, end: date, queue: str | None = None) -> dict:
    if start > end or (end - start).days > 366:
        raise ValueError('Invalid period (max 366 days)')
    if queue is not None and queue not in QUEUES:
        raise ValueError('Unknown queue')
    if not path.is_file():
        raise FileNotFoundError(f'Dataset does not exist: {path}')
    with database(path, readonly=False) as conn:
        ensure_schema(conn)
        conn.execute('BEGIN IMMEDIATE')
        try:
            latest = conn.execute('SELECT id FROM ingestion ORDER BY id DESC LIMIT 1').fetchone()
            if latest is None:
                raise ValueError('Cannot snapshot a dataset without import provenance')
            period = (start.isoformat(), end.isoformat(), queue or 'all', latest['id'])
            found = conn.execute('''SELECT id, recorded_at, payload_sha256
                FROM metric_snapshots WHERE period_start=? AND period_end=?
                AND queue=? AND ingestion_id=?''', period).fetchone()
            if found is not None:
                conn.rollback()
                return {'id': found['id'], 'created': False,
                        'recorded_at': found['recorded_at'], 'sha256': found['payload_sha256']}
            result = overview(conn, start, end, queue)
            payload = json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
            recorded_at = datetime.now(UTC).isoformat(timespec='seconds')
            cursor = conn.execute('''INSERT INTO metric_snapshots
                (recorded_at,period_start,period_end,queue,ingestion_id,payload_json,payload_sha256)
                VALUES (?,?,?,?,?,?,?)''', (recorded_at, *period, payload, digest))
            conn.commit()
            return {'id': cursor.lastrowid, 'created': True, 'recorded_at': recorded_at, 'sha256': digest}
        except Exception:
            conn.rollback()
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description='Record an immutable metrics snapshot')
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--start', type=date.fromisoformat, required=True)
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    parser.add_argument('--queue', choices=sorted(QUEUES))
    args = parser.parse_args()
    print(json.dumps(capture(args.db, args.start, args.end, args.queue), indent=2))


if __name__ == '__main__':
    main()
