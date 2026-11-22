from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .db import database
from .metrics import overview, tickets


def create_app(path: Path | None = None) -> FastAPI:
    data_path = path if path is not None else Path(os.getenv('DATA_PATH', 'data/demo.sqlite'))
    app = FastAPI(title='Operations Dashboard API', version='1.1.0-rc.1')
    frontend_origin = os.getenv('FRONTEND_ORIGIN', 'http://127.0.0.1:5173')
    app.add_middleware(CORSMiddleware, allow_origins=[frontend_origin], allow_methods=['GET'],
                       allow_headers=['Accept'])

    @app.get('/health')
    def health():
        return {'status': 'ok'}

    def check_period(start: date, end: date) -> None:
        if start > end or (end - start).days > 366:
            raise HTTPException(status_code=422, detail='Invalid period (max 366 days)')

    @app.get('/api/overview')
    def get_overview(
        start: date = Query(default_factory=lambda: date.today() - timedelta(days=89)),  # noqa: B008
        end: date = Query(default_factory=date.today),  # noqa: B008
        queue: Literal['commercial', 'support', 'billing'] | None = None,
    ):
        check_period(start, end)
        try:
            with database(data_path) as db:
                return overview(db, start, end, queue)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail='Seed dataset before starting API') from exc

    @app.get('/api/tickets')
    def get_tickets(
        start: date = Query(default_factory=lambda: date.today() - timedelta(days=89)),  # noqa: B008
        end: date = Query(default_factory=date.today),  # noqa: B008
        queue: Literal['commercial', 'support', 'billing'] | None = None,
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=10000),
    ):
        check_period(start, end)
        try:
            with database(data_path) as db:
                return tickets(db, start, end, queue, limit=limit, offset=offset)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail='Seed dataset before starting API') from exc

    @app.get('/api/imports')
    def list_imports(limit: int = Query(10, ge=1, le=50)):
        try:
            with database(data_path) as db:
                history = db.execute('''SELECT id, source, updated_at, sha256, accepted_count,
                    rejected_count, duplicate_count FROM ingestion
                    ORDER BY id DESC LIMIT ?''', (limit,)).fetchall()
                return {'items': [dict(record) for record in history]}
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail='Seed dataset before starting API') from exc

    @app.get('/api/snapshots')
    def list_snapshots(limit: int = Query(20, ge=1, le=100)):
        try:
            with database(data_path) as db:
                history = db.execute("""SELECT id, recorded_at, period_start, period_end,
                    queue, ingestion_id, payload_sha256 FROM metric_snapshots
                    ORDER BY id DESC LIMIT ?""", (limit,)).fetchall()
                return {'items': [dict(record) for record in history]}
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail='Seed dataset before starting API') from exc

    @app.get('/api/snapshots/{snapshot_id}')
    def snapshot_detail(snapshot_id: int):
        try:
            with database(data_path) as db:
                row = db.execute('SELECT payload_json FROM metric_snapshots WHERE id=?',
                                 (snapshot_id,)).fetchone()
                if row is None:
                    raise HTTPException(status_code=404, detail='Snapshot not found')
                import json
                return json.loads(row['payload_json'])
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail='Seed dataset before starting API') from exc

    @app.get('/api/imports/{import_id}/issues')
    def import_issues(import_id: int, limit: int = Query(100, ge=1, le=500),
                      offset: int = Query(0, ge=0)):
        try:
            with database(data_path) as db:
                present = db.execute('SELECT 1 FROM ingestion WHERE id=?', (import_id,)).fetchone()
                if not present:
                    raise HTTPException(status_code=404, detail='Import not found')
                total = db.execute('SELECT COUNT(*) FROM ingestion_errors WHERE ingestion_id=?',
                                   (import_id,)).fetchone()[0]
                rows = db.execute("""SELECT line_number, record_id, reason FROM ingestion_errors
                    WHERE ingestion_id=? ORDER BY line_number, record_id LIMIT ? OFFSET ?""",
                    (import_id, limit, offset)).fetchall()
                return {'total': total, 'items': [dict(r) for r in rows],
                        'limit': limit, 'offset': offset}
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail='Seed dataset before starting API') from exc

    return app


app = create_app()
