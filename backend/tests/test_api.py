from datetime import UTC, datetime

import pytest
from app.main import create_app
from app.seed import seed
from fastapi.testclient import TestClient


@pytest.fixture
def env(tmp_path):
    db_path = tmp_path / 'demo.sqlite'
    anchor = datetime.now(UTC)
    seed(db_path, anchor=anchor, count=180)
    with TestClient(create_app(db_path)) as client:
        yield client


def test_overview_counts_match_rows(env):
    res = env.get('/api/overview')
    assert res.status_code == 200
    data = res.json()
    totals = data['totals']
    assert totals['tickets'] == 180
    assert totals['open'] + totals['resolved'] + totals['cancelled'] == 180
    assert totals['eligible_sla'] <= totals['tickets']
    assert 0 <= totals['sla_percent'] <= 100
    assert sum(row['tickets'] for row in data['by_queue']) == 180


def test_queue_filter_and_pagination(env):
    period = {'queue': 'support', 'limit': 5, 'offset': 5}
    res = env.get('/api/tickets', params=period)
    assert res.status_code == 200
    assert len(res.json()['items']) == 5
    assert all(row['queue'] == 'support' for row in res.json()['items'])
    overview = env.get('/api/overview', params={'queue': 'support'}).json()
    assert res.json()['total'] == overview['totals']['tickets']


def test_invalid_period_and_query(env):
    assert env.get('/api/overview', params={'start': '2026-02-02', 'end': '2026-01-01'}).status_code == 422
    assert env.get('/api/tickets', params={'queue': "' OR 1=1 --"}).status_code == 422
    assert env.get('/api/tickets', params={'limit': 1000}).status_code == 422


def test_missing_database_is_explicit(tmp_path):
    with TestClient(create_app(tmp_path / 'missing.db')) as client:
        assert client.get('/api/overview').status_code == 503


def test_seed_never_overwrites(tmp_path):
    file = tmp_path / 'data.db'
    seed(file, count=5)
    with pytest.raises(FileExistsError):
        seed(file, count=10)
