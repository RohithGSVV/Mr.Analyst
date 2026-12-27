import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

try:
    import psycopg
except ImportError:
    psycopg = None

DATABASE_ERRORS = (sqlite3.Error,) + ((psycopg.Error,) if psycopg else ())

ROOT = Path(__file__).resolve().parent

def load_config():
    config = ROOT / ".env"
    if config.exists():
        for line in config.read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))

load_config()

@contextmanager
def connection():
    url = os.getenv("DATABASE_URL")
    if url:
        import psycopg
        from psycopg.rows import dict_row
        db = psycopg.connect(url, row_factory=dict_row)
    else:
        path = Path(os.getenv("ANALYST_DB", ROOT / "data" / "analyst.sqlite"))
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def query(db, sql, args=()):
    if not isinstance(db, sqlite3.Connection):
        sql = sql.replace("?", "%s")
    return db.execute(sql, args)

def rows(db, table):
    return [dict(r) for r in db.execute("SELECT * FROM " + table)]

def init(refresh=False):
    with connection() as db:
        for sql in (ROOT / "schema.sql").read_text(encoding="utf-8").split(";"):
            if sql.strip():
                db.execute(sql)
        import json
        seed = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        for table in ("teams", "events", "results"):
            for entry in seed[table]:
                fields = list(entry)
                sql = f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)}) ON CONFLICT DO NOTHING"
                if refresh:
                    primary = {"teams": ("id",), "events": ("id",), "results": ("event_id", "team_id", "stage")}[table]
                    changes = ",".join(f"{f}=excluded.{f}" for f in fields if f not in primary)
                    sql = sql.replace("ON CONFLICT DO NOTHING", f"ON CONFLICT ({','.join(primary)}) DO UPDATE SET {changes}")
                query(db, sql, tuple(entry.values()))
