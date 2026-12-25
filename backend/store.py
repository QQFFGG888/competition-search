"""SQLite 负责跨线程共享任务、缓存和全站每日上限。"""
import os
import json
import time
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(os.getenv("APP_DATA", BASE / "runtime")).resolve()
UPLOADS = ROOT / "uploads"
LIMIT = 200
TZ = timezone(timedelta(hours=8))


def today():
    return datetime.now(TZ).date().isoformat()


@contextmanager
def db():
    con = sqlite3.connect(ROOT / "app.sqlite3", timeout=10)
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    UPLOADS.mkdir(parents=True, exist_ok=True, mode=0o700)
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,state TEXT,created REAL,result TEXT);
        CREATE TABLE IF NOT EXISTS cache(id TEXT PRIMARY KEY,expires REAL,payload TEXT);
        CREATE TABLE IF NOT EXISTS usage(day TEXT PRIMARY KEY,calls INTEGER NOT NULL);
        """)
        c.execute("UPDATE jobs SET state='error',result=? WHERE state='running'",
                  (json.dumps({"error":"服务重启，请重新上传"}),))


def remaining():
    with db() as c:
        row = c.execute("SELECT calls FROM usage WHERE day=?", (today(),)).fetchone()
        return LIMIT - (row[0] if row else 0)


def consume(day):
    # 每一次外发请求前原子扣减，请求报错也计入。缓存命中不经过此处。
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if day != today():
            return False
        return c.execute("""INSERT INTO usage VALUES (?,1)
            ON CONFLICT(day) DO UPDATE SET calls=calls+1 WHERE calls < ?""",
                         (day,LIMIT)).rowcount == 1


def cache_get(key):
    with db() as c:
        row = c.execute("SELECT payload FROM cache WHERE id=? AND expires>?", (key,time.time())).fetchone()
    return json.loads(row[0]) if row else None


def cache_set(key, result):
    with db() as c:
        c.execute("DELETE FROM cache WHERE expires<=?", (time.time(),))
        c.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)", (key,time.time()+21600,json.dumps(result)))


def job(key, state, payload):
    with db() as c:
        c.execute("INSERT OR REPLACE INTO jobs VALUES (?,?,?,?)", (key,state,time.time(),json.dumps(payload)))


def lookup(key):
    with db() as c:
        row = c.execute("SELECT state,result FROM jobs WHERE id=?", (key,)).fetchone()
    return {"state":row[0], **json.loads(row[1])} if row else None
