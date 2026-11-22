"""Atomic CSV ingestion with explicit row-level quality decisions.

The CLI never overwrites a database or silently updates an existing ticket ID.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from .db import database
from .seed import ensure_schema

COLUMNS = ('id', 'opened_at', 'first_response_at', 'resolved_at', 'due_at',
           'status', 'queue', 'assignee')
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,39}\Z')
STATUS = {'open', 'resolved', 'cancelled'}
QUEUES = {'commercial', 'support', 'billing'}
MAX_BYTES = 50 * 1024 * 1024


def _utc(value: str, name: str, *, optional: bool = False) -> datetime | None:
    if not value:
        if optional:
            return None
        raise ValueError(f'{name} is required')
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f'{name} must be ISO 8601') from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f'{name} needs a timezone offset')
    return parsed.astimezone(UTC)


def validate(row: dict[str, str]) -> tuple[str | None, ...]:
    key = row['id'].strip()
    if not IDENTIFIER.fullmatch(key):
        raise ValueError('invalid identifier')
    status = row['status'].strip()
    queue = row['queue'].strip()
    if status not in STATUS or queue not in QUEUES:
        raise ValueError('unsupported status or queue')
    opened = _utc(row['opened_at'].strip(), 'opened_at')
    first = _utc(row['first_response_at'].strip(), 'first_response_at', optional=True)
    due = _utc(row['due_at'].strip(), 'due_at', optional=True)
    resolved = _utc(row['resolved_at'].strip(), 'resolved_at', optional=True)
    if any(value is not None and value < opened for value in (first, due, resolved)):
        raise ValueError('event timestamp precedes opened_at')
    if (status == 'resolved') != (resolved is not None):
        raise ValueError('resolved_at must match resolved status')
    assignee = row['assignee'].strip() or None
    if assignee is not None and (len(assignee) > 80 or any(ord(ch) < 32 for ch in assignee)):
        raise ValueError('invalid assignee')
    def iso(value: datetime | None) -> str | None:
        return value.isoformat() if value else None
    return key, iso(opened), iso(first), iso(resolved), iso(due), status, queue, assignee


def import_file(path: Path, target: Path, *, source: str = 'manual-csv') -> dict[str, int]:
    if not path.is_file() or not (0 < path.stat().st_size <= MAX_BYTES):
        raise ValueError('Input must be a non-empty CSV file of at most 50 MiB')
    if len(source) > 100 or not source or not re.fullmatch(r'[A-Za-z0-9_.-]+', source):
        raise ValueError('Invalid source name')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    target.parent.mkdir(parents=True, exist_ok=True)
    # Holding a single write transaction prevents half-imported batches.
    with database(target, readonly=False) as db:
        ensure_schema(db)
        try:
            with path.open('r', encoding='utf-8-sig', newline='') as handle:
                reader = csv.DictReader(handle, strict=True)
                if reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames) or set(reader.fieldnames) != set(COLUMNS):
                    raise ValueError('CSV columns do not match the documented schema')
                db.execute('BEGIN IMMEDIATE')
                job = db.execute('INSERT INTO ingestion (source,updated_at,sha256,accepted_count,rejected_count,duplicate_count)'
                    ' VALUES (?,?,?,0,0,0)', (source, datetime.now(UTC).isoformat(), digest))
                job_id = job.lastrowid
                counts = {'accepted': 0, 'rejected': 0, 'duplicate': 0}
                for row in reader:
                    line = reader.line_num
                    key = row.get('id') if isinstance(row.get('id'), str) else ''
                    try:
                        if None in row or any(value is None for value in row.values()):
                            raise ValueError('incorrect number of columns')
                        record = validate(row)
                        db.execute('INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?)', record)
                        counts['accepted'] += 1
                    except sqlite3.IntegrityError:
                        counts['duplicate'] += 1
                        db.execute('INSERT INTO ingestion_errors VALUES (?,?,?,?)',
                                   (job_id, line, key[:40], 'duplicate identifier'))
                    except ValueError as exc:
                        counts['rejected'] += 1
                        db.execute('INSERT INTO ingestion_errors VALUES (?,?,?,?)',
                                   (job_id, line, key[:40], str(exc)))
                db.execute('UPDATE ingestion SET accepted_count=?,rejected_count=?,duplicate_count=? WHERE id=?',
                           (counts['accepted'], counts['rejected'], counts['duplicate'], job_id))
                db.commit()
                return counts
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description='Import a CSV batch into the analytics database')
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--source', default='manual-csv')
    args = parser.parse_args()
    print(import_file(args.input, args.db, source=args.source))


if __name__ == '__main__':
    main()
