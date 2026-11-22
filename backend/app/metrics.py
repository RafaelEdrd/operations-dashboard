from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime


def _filters(start: date, end: date, queue: str | None) -> tuple[str, dict]:
    clauses = ['date(opened_at) BETWEEN :start AND :end']
    params: dict = {'start': start.isoformat(), 'end': end.isoformat()}
    if queue:
        clauses.append('queue = :queue')
        params['queue'] = queue
    return ' AND '.join(clauses), params


def overview(conn: sqlite3.Connection, start: date, end: date, queue: str | None) -> dict:
    where, params = _filters(start, end, queue)
    now = datetime.now(UTC).isoformat()
    params['now'] = now
    total = conn.execute(f'''SELECT
        COUNT(*) AS tickets,
        COALESCE(SUM(status='open'),0) AS open,
        COALESCE(SUM(status='resolved'),0) AS resolved,
        COALESCE(SUM(status='cancelled'),0) AS cancelled,
        COALESCE(SUM(first_response_at IS NULL),0) AS missing_response,
        COALESCE(SUM(assignee IS NULL),0) AS unassigned,
        COALESCE(SUM(CASE WHEN first_response_at IS NOT NULL AND due_at IS NOT NULL
                AND first_response_at<=due_at THEN 1 ELSE 0 END),0) AS within_sla,
        COALESCE(SUM(CASE WHEN due_at IS NOT NULL AND (first_response_at IS NOT NULL
                OR due_at<=:now) THEN 1 ELSE 0 END),0) AS eligible_sla,
        ROUND(AVG(CASE WHEN first_response_at IS NOT NULL THEN
              (julianday(first_response_at)-julianday(opened_at))*24*60 END),1) AS avg_first_response_minutes
      FROM tickets WHERE {where}''', params).fetchone()

    opened = {row['day']: row['n'] for row in conn.execute(f'''
        SELECT date(opened_at) AS day, COUNT(*) AS n
        FROM tickets WHERE {where} GROUP BY date(opened_at)''', params)}
    resolution_where = 'date(resolved_at) BETWEEN :start AND :end'
    if queue:
        resolution_where += ' AND queue=:queue'
    resolved = {row['day']: row['n'] for row in conn.execute(f'''
        SELECT date(resolved_at) AS day, COUNT(*) AS n FROM tickets
        WHERE status='resolved' AND {resolution_where} GROUP BY date(resolved_at)''', params)}
    all_days = sorted(set(opened) | set(resolved))
    daily = [{'day': day, 'opened': opened.get(day, 0), 'resolved': resolved.get(day, 0)}
             for day in all_days]
    queues = conn.execute(f'''SELECT queue, COUNT(*) AS tickets,
                SUM(status='resolved') AS resolved,
                SUM(first_response_at IS NULL) AS no_response
            FROM tickets WHERE {where} GROUP BY queue ORDER BY tickets DESC, queue''', params).fetchall()
    ingestion = conn.execute('SELECT source, updated_at, accepted_count, rejected_count, duplicate_count FROM ingestion ORDER BY id DESC LIMIT 1').fetchone()
    return {
        'period': {'start': start.isoformat(), 'end': end.isoformat(), 'queue': queue or 'all'},
        'totals': {
            **{key: int(total[key]) for key in ('tickets', 'open', 'resolved', 'cancelled', 'missing_response', 'unassigned', 'within_sla', 'eligible_sla')},
            'avg_first_response_minutes': total['avg_first_response_minutes'],
            'sla_percent': round(total['within_sla'] / total['eligible_sla'] * 100, 1)
            if total['eligible_sla'] else None,
        },
        'daily': daily,
        'by_queue': [dict(row) for row in queues],
        'quality': {
            'missing_response': total['missing_response'],
            'unassigned': total['unassigned'],
            'rejected_on_ingest': ingestion['rejected_count'] if ingestion else 0,
            'duplicates_on_ingest': ingestion['duplicate_count'] if ingestion else 0,
        },
        'source': dict(ingestion) if ingestion else None,
    }


def tickets(conn: sqlite3.Connection, start: date, end: date, queue: str | None, *,
            limit: int = 25, offset: int = 0) -> dict:
    where, params = _filters(start, end, queue)
    params.update(limit=limit, offset=offset)
    count = conn.execute(f'SELECT COUNT(*) FROM tickets WHERE {where}', params).fetchone()[0]
    rows = conn.execute(f'''SELECT id, opened_at, first_response_at, due_at,
                status, queue, assignee FROM tickets WHERE {where}
                ORDER BY opened_at DESC, id LIMIT :limit OFFSET :offset''', params).fetchall()
    return {'total': count, 'items': [dict(row) for row in rows], 'limit': limit, 'offset': offset}
