import json
import os
import sqlite3
import time

from .match import DEFAULT_CONF

PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "..", "data.db"))


def conn():
    c = sqlite3.connect(PATH)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, source TEXT, company TEXT, title TEXT, url TEXT,
        career TEXT, location TEXT, body TEXT, tags TEXT, deadline TEXT, first_seen REAL, last_seen REAL);
    CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
    CREATE TABLE IF NOT EXISTS marks(id TEXT PRIMARY KEY, m TEXT);
    CREATE TABLE IF NOT EXISTS runs(ts REAL, source TEXT, n INTEGER, error TEXT);
    """)
    return c


def get_conf():
    with conn() as c:
        row = c.execute("SELECT v FROM settings WHERE k='conf'").fetchone()
    return {**DEFAULT_CONF, **(json.loads(row[0]) if row else {})}


def set_conf(conf):
    with conn() as c:
        c.execute("REPLACE INTO settings VALUES('conf', ?)", (json.dumps(conf, ensure_ascii=False),))


def known_ids():
    """상세 페이지를 다시 받지 않아도 되는 공고. 본문에 줄바꿈이 없으면(옛 형식) 다시 받아 갱신한다."""
    with conn() as c:
        return {r[0] for r in c.execute("SELECT id FROM jobs WHERE body LIKE '%'||char(10)||'%'")}


def save(jobs, now):
    """새 공고는 insert, 기존 공고는 last_seen만 갱신. 새 id 목록 반환."""
    new = []
    with conn() as c:
        for j in jobs:
            cur = c.execute("""INSERT OR IGNORE INTO jobs VALUES(:id,:source,:company,:title,:url,:career,
                :location,:body,:tags,:deadline,:now,:now)""", {**j, "now": now})
            if cur.rowcount:
                new.append(j["id"])
            else:
                c.execute("UPDATE jobs SET last_seen=?1, body=CASE WHEN ?2<>'' THEN ?2 ELSE body END WHERE id=?3",
                          (now, j["body"], j["id"]))
    return new


def log_run(source, n, error=""):
    with conn() as c:
        c.execute("INSERT INTO runs VALUES(?,?,?,?)", (time.time(), source, n, error))


def recent_jobs(days=3):
    """최근 크롤링에서 계속 보인 공고만(마감·삭제된 공고 자동 제외)."""
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM jobs WHERE last_seen > ? ORDER BY first_seen DESC", (time.time() - days * 86400,))]


def runs(n=40):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM runs ORDER BY ts DESC LIMIT ?", (n,))]


def marks():
    with conn() as c:
        return {r[0]: r[1] for r in c.execute("SELECT id, m FROM marks")}


def set_mark(id, m):
    """m: 'star' | 'hide' | '' (해제)"""
    with conn() as c:
        if m in ("star", "hide"):
            c.execute("REPLACE INTO marks VALUES(?,?)", (id, m))
        else:
            c.execute("DELETE FROM marks WHERE id=?", (id,))


def get_job(id):
    with conn() as c:
        r = c.execute("SELECT * FROM jobs WHERE id=?", (id,)).fetchone()
    return dict(r) if r else None


def mma_companies():
    with conn() as c:
        return [r[0] for r in c.execute("SELECT company FROM jobs WHERE source='mma'")]
