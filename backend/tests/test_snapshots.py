from datetime import date

from app.db import database
from app.importer import import_file
from app.main import create_app
from app.snapshots import capture
from fastapi.testclient import TestClient

HEADER = 'id,opened_at,first_response_at,resolved_at,due_at,status,queue,assignee\n'
BASE = '2026-11-01T10:00:00+00:00'
DUE = '2026-11-01T12:00:00+00:00'


def test_snapshot_is_immutable_for_same_source_and_new_import_changes_version(tmp_path):
    source = tmp_path / 'tickets.csv'
    db_path = tmp_path / 'analytics.sqlite'
    source.write_text(HEADER + f'TKT-1,{BASE},,,{DUE},open,support,\n')
    import_file(source, db_path)
    start, end = date(2026, 11, 1), date(2026, 11, 3)
    first = capture(db_path, start, end)
    duplicate_capture = capture(db_path, start, end)
    assert first['created'] is True
    assert duplicate_capture == {**first, 'created': False}
    source.write_text(HEADER + f'TKT-2,{BASE},,,{DUE},open,support,\n')
    import_file(source, db_path)
    second = capture(db_path, start, end)
    assert second['id'] != first['id']
    with TestClient(create_app(db_path)) as client:
        entries = client.get('/api/snapshots').json()['items']
        assert len(entries) == 2
        old = client.get(f"/api/snapshots/{first['id']}").json()
        new = client.get(f"/api/snapshots/{second['id']}").json()
        assert old['totals']['tickets'] == 1
        assert new['totals']['tickets'] == 2
        assert client.get('/api/snapshots/9999').status_code == 404
    with database(db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM metric_snapshots').fetchone()[0] == 2


def test_import_error_details_are_paginated_and_data_is_not_exposed(tmp_path):
    source = tmp_path / 'broken.csv'
    db_path = tmp_path / 'analytics.sqlite'
    source.write_text(HEADER + f'TKT-1,{BASE},,,{DUE},open,support,\n' +
                      f'TKT-1,{BASE},,,{DUE},open,support,\n' +
                      f'TKT-2,{BASE},,,{DUE},invalid,support,\n')
    import_file(source, db_path)
    with TestClient(create_app(db_path)) as client:
        result = client.get('/api/imports/1/issues', params={'limit': 1}).json()
        assert result['total'] == 2
        assert len(result['items']) == 1
        assert 'reason' in result['items'][0]
        assert client.get('/api/imports/987/issues').status_code == 404
