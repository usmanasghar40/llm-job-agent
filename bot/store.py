"""SQLite persistence: seen offers, pending drafts, sent applications, follow-ups."""

import json
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS offers (
    key         TEXT PRIMARY KEY,
    source      TEXT,
    title       TEXT,
    company     TEXT,
    url         TEXT,
    payload     TEXT,           -- full Offer dict as JSON
    fit_score   INTEGER,
    cv_file     TEXT,
    cover_letter TEXT,
    state       TEXT,           -- new | proposed | approved | applied | skipped | error
    tg_message_id INTEGER,
    created_at  REAL,
    updated_at  REAL
);
CREATE TABLE IF NOT EXISTS applications (
    key         TEXT PRIMARY KEY,
    company     TEXT,
    title       TEXT,
    source      TEXT,
    url         TEXT,
    cv_file     TEXT,
    method      TEXT,           -- email | manual
    applied_at  REAL,
    followup_at REAL,
    followed_up INTEGER DEFAULT 0,
    status      TEXT DEFAULT 'applied'   -- applied | replied | interview | rejected | closed
);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
"""


@contextmanager
def db():
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init():
    with db() as con:
        con.executescript(SCHEMA)


# --- offers ---------------------------------------------------------------

def offer_seen(key: str) -> bool:
    with db() as con:
        return con.execute("SELECT 1 FROM offers WHERE key=?", (key,)).fetchone() is not None


def record_offer(offer, state="new"):
    now = time.time()
    with db() as con:
        con.execute(
            """INSERT OR IGNORE INTO offers
               (key, source, title, company, url, payload, state, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (offer.key, offer.source, offer.title, offer.company, offer.url,
             json.dumps(offer.as_dict(), ensure_ascii=False), state, now, now),
        )


def update_offer(key: str, **fields):
    if not fields:
        return
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k}=?" for k in fields)
    with db() as con:
        con.execute(f"UPDATE offers SET {cols} WHERE key=?", (*fields.values(), key))


def get_offer(key: str):
    with db() as con:
        row = con.execute("SELECT * FROM offers WHERE key=?", (key,)).fetchone()
        return dict(row) if row else None


# --- applications -------------------------------------------------------------

def record_application(offer, cv_file, method):
    now = time.time()
    with db() as con:
        con.execute(
            """INSERT OR REPLACE INTO applications
               (key, company, title, source, url, cv_file, method, applied_at, followup_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (offer["key"], offer["company"], offer["title"], offer["source"],
             offer["url"], cv_file, method, now,
             now + config.FOLLOWUP_DAYS * 86400),
        )


def due_followups():
    now = time.time()
    with db() as con:
        rows = con.execute(
            "SELECT * FROM applications WHERE followed_up=0 AND status='applied' "
            "AND followup_at<=?", (now,)).fetchall()
        return [dict(r) for r in rows]


def mark_followed_up(key: str):
    with db() as con:
        con.execute("UPDATE applications SET followed_up=1 WHERE key=?", (key,))


def stats():
    with db() as con:
        total = con.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
        week = con.execute(
            "SELECT COUNT(*) FROM applications WHERE applied_at>=?",
            (time.time() - 7 * 86400,)).fetchone()[0]
        return {"total": total, "last_7d": week}


# --- kv ---------------------------------------------------------------------

def kv_get(k, default=None):
    with db() as con:
        row = con.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return row[0] if row else default


def kv_set(k, v):
    with db() as con:
        con.execute("INSERT OR REPLACE INTO kv (k, v) VALUES (?,?)", (k, str(v)))
