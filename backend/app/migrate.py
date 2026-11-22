"""Explicit, non-destructive schema upgrade; API remains strictly read-only."""
from __future__ import annotations

import argparse
from pathlib import Path

from .db import database
from .seed import ensure_schema


def migrate(path: Path) -> int:
    if not path.is_file():
        raise FileNotFoundError(f'Refusing to initialize missing database: {path}')
    with database(path, readonly=False) as conn:
        previous = conn.execute('PRAGMA user_version').fetchone()[0]
        ensure_schema(conn)
        return previous


def main() -> None:
    parser = argparse.ArgumentParser(description='Upgrade an existing operations database')
    parser.add_argument('--db', type=Path, required=True)
    args = parser.parse_args()
    previous = migrate(args.db)
    print(f'Schema upgraded from v{previous} to v2 without changing ticket data.')


if __name__ == '__main__':
    main()
