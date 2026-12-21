"""Shared by the tests: a base that already holds a repository, D1, since
every source needs one."""

from genealocli import database


def connect(path=":memory:", **options):
    conn = database.connect(path, **options)
    if not conn.execute("SELECT 1 FROM repository").fetchone():
        conn.execute("INSERT INTO repository (code, name) VALUES ('D1', 'Archives')")
    return conn
