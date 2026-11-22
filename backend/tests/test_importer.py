import csv

import pytest
from app.db import database
from app.importer import import_file
from app.main import create_app
from fastapi.testclient import TestClient

HEADER = 'id,opened_at,first_response_at,resolved_at,due_at,status,queue,assignee\n'
OPEN = '2026-11-01T10:00:00+00:00'
ANSWER = '2026-11-01T10:03:00+00:00'
DUE = '2026-11-01T12:00:00+00:00'
DONE = '2026-11-02T13:00:00+00:00'


def test_import_tracks_rejections_duplicates_and_exact_source(tmp_path):
    input_path = tmp_path / 'tickets.csv'
    db_path = tmp_path / 'ops.db'
    input_path.write_text(HEADER +
        f'TKT-01,{OPEN},{ANSWER},{DONE},{DUE},resolved,support,team-a\n' +
        f'TKT-02,{OPEN},,,{DUE},open,billing,\n' +
        f'TKT-01,{OPEN},,,{DUE},open,billing,\n' +
        f'TKT-03,{OPEN},,,{DUE},resolved,support,team-c\n')
    counts = import_file(input_path, db_path, source='qa-batch')
    assert counts == {'accepted': 2, 'rejected': 1, 'duplicate': 1}
    with database(db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 2
        assert conn.execute('SELECT COUNT(*) FROM ingestion_errors').fetchone()[0] == 2
        assert len(conn.execute('SELECT sha256 FROM ingestion').fetchone()[0]) == 64
    with TestClient(create_app(db_path)) as client:
        history = client.get('/api/imports').json()['items']
        assert history[0]['source'] == 'qa-batch'
        overview = client.get('/api/overview', params={
            'start': '2026-11-01', 'end': '2026-11-02'}).json()
        assert overview['totals']['tickets'] == 2
        assert overview['daily'] == [
            {'day': '2026-11-01', 'opened': 2, 'resolved': 0},
            {'day': '2026-11-02', 'opened': 0, 'resolved': 1},
        ]
        assert overview['quality']['rejected_on_ingest'] == 1
        assert overview['quality']['duplicates_on_ingest'] == 1


def test_import_duplicate_on_second_batch_preserves_existing_ticket(tmp_path):
    file = tmp_path / 'tickets.csv'
    db_path = tmp_path / 'ops.db'
    file.write_text(HEADER + f'TKT-01,{OPEN},,,{DUE},open,billing,\n')
    assert import_file(file, db_path)['accepted'] == 1
    assert import_file(file, db_path)['duplicate'] == 1
    with database(db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 1
        assert conn.execute('SELECT COUNT(*) FROM ingestion').fetchone()[0] == 2


def test_malformed_csv_does_not_partially_apply_batch(tmp_path):
    file = tmp_path / 'bad.csv'
    db_path = tmp_path / 'ops.db'
    file.write_text(HEADER + f'TKT-01,{OPEN},,,{DUE},open,support,\n' +
                    '"unclosed,data\n')
    with pytest.raises(csv.Error):
        import_file(file, db_path)
    with database(db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM ingestion').fetchone()[0] == 0


def test_import_rejects_csv_missing_columns(tmp_path):
    file = tmp_path / 'bad.csv'
    file.write_text('id,status\nTKT-01,open\n')
    with pytest.raises(ValueError, match='columns'):
        import_file(file, tmp_path / 'db.sqlite')


def test_legacy_ingestion_schema_upgrades_without_dropping_tickets(tmp_path):
    import sqlite3

    db_path = tmp_path / 'legacy.sqlite'
    with sqlite3.connect(db_path) as conn:
        conn.execute('CREATE TABLE ingestion (id INTEGER PRIMARY KEY,source TEXT NOT NULL,'
                     'updated_at TEXT NOT NULL,accepted_count INTEGER NOT NULL,'
                     'rejected_count INTEGER NOT NULL,duplicate_count INTEGER NOT NULL)')
        conn.execute('INSERT INTO ingestion (source,updated_at,accepted_count,rejected_count,duplicate_count)'
                     " VALUES ('legacy','2026-11-01',1,0,0)")
        conn.commit()
    path = tmp_path / 'tickets.csv'
    path.write_text(HEADER + f'ADDED-01,{OPEN},,,{DUE},open,support,\n')
    result = import_file(path, db_path, source='migration-test')
    assert result['accepted'] == 1
    with database(db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM ingestion').fetchone()[0] == 2
        cols = {row['name'] for row in conn.execute('PRAGMA table_info(ingestion)')}
        assert 'sha256' in cols
        assert conn.execute('PRAGMA user_version').fetchone()[0] == 2
