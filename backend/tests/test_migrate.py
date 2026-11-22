from datetime import UTC, datetime

import pytest
from app.db import database
from app.migrate import migrate
from app.seed import seed


def test_upgrade_keeps_records_and_is_idempotent(tmp_path):
    db_path = tmp_path / 'ops.sqlite'
    seed(db_path, anchor=datetime.now(UTC), count=5)
    with database(db_path, readonly=False) as conn:
        conn.execute('DROP TABLE metric_snapshots')
        conn.execute('PRAGMA user_version=1')
        conn.commit()
    assert migrate(db_path) == 1
    assert migrate(db_path) == 2
    with database(db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 5
        assert conn.execute('PRAGMA user_version').fetchone()[0] == 2
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='metric_snapshots'").fetchone() is not None
    with pytest.raises(FileNotFoundError):
        migrate(tmp_path / 'not-a-database.sqlite')
