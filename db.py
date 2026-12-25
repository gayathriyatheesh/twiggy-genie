import os
import ssl
from urllib.parse import urlparse

import pg8000.dbapi
from dotenv import load_dotenv

load_dotenv()


class DictCursor:
    def __init__(self, cur):
        self._cur = cur

    def _row_to_dict(self, row):
        if row is None or not self._cur.description:
            return row
        cols = [d[0] for d in self._cur.description]
        return dict(zip(cols, row))

    def fetchone(self):
        return self._row_to_dict(self._cur.fetchone())

    def fetchall(self):
        return [self._row_to_dict(r) for r in self._cur.fetchall()]


class DictConn:
    """One connection per request. `with connect() as conn` commits, or rolls back on error."""

    def __init__(self, raw_conn):
        self._conn = raw_conn

    def execute(self, sql, params=None):
        cur = self._conn.cursor()
        if params is None:
            cur.execute(sql)
        else:
            cur.execute(sql, params)
        return DictCursor(cur)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.close()


def connect():
    url = urlparse(os.environ["DATABASE_URL"])
    ssl_context = ssl.create_default_context()
    raw = pg8000.dbapi.connect(
        user=url.username,
        password=url.password,
        host=url.hostname,
        port=url.port or 5432,
        database=url.path.lstrip("/"),
        ssl_context=ssl_context,
    )
    return DictConn(raw)