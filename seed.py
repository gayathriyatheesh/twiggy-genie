"""Creates the tables and loads the dataset. Safe to run more than once."""
import json
import os
import ssl
from pathlib import Path
from urllib.parse import urlparse

import pg8000.dbapi
from dotenv import load_dotenv

load_dotenv()
ROOT = Path(__file__).parent


def connect_neon():
    url = urlparse(os.environ["DATABASE_URL"])
    ssl_context = ssl.create_default_context()
    return pg8000.dbapi.connect(
        user=url.username,
        password=url.password,
        host=url.hostname,
        port=url.port or 5432,
        database=url.path.lstrip("/"),
        ssl_context=ssl_context,
    )


def insert_batch(cur, table, rows, chunk_size=500):
    cols = list(rows[0])
    col_names = ", ".join(cols)
    row_placeholder = "(" + ", ".join(["%s"] * len(cols)) + ")"

    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        marks = ", ".join([row_placeholder] * len(chunk))
        values = [r[c] for r in chunk for c in cols]
        sql = f"insert into {table} ({col_names}) values {marks} on conflict (id) do nothing"
        cur.execute(sql, values)


print("Connecting to Neon...")
conn = connect_neon()
try:
    cur = conn.cursor()
    print("Creating tables...")
    cur.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
    for table in ("restaurants", "dishes"):
        data = json.loads((ROOT / "data" / f"{table}.json").read_text(encoding="utf-8"))
        print(f"Inserting {len(data)} rows into {table}...")
        insert_batch(cur, table, data)
    conn.commit()
    for table in ("restaurants", "dishes"):
        cur.execute(f"select count(*) from {table}")
        print(table, cur.fetchone()[0])
finally:
    conn.close()