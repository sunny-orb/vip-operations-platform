"""Persistent, revocable sessions; browser credentials are stored only as digests."""

import hashlib
import json
import os
import secrets
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from time import time


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class AuthStore:
    def __init__(self, path: Path, app_id: str, clock: Callable[[], float] = time):
        self.path = path
        self.app_id = app_id
        self.clock = clock
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
        path.chmod(0o600)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS login_attempts (
                    state_hash TEXT PRIMARY KEY, app_id TEXT NOT NULL,
                    browser_hash TEXT NOT NULL, verifier TEXT NOT NULL,
                    return_to TEXT NOT NULL, expires_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, app_id TEXT NOT NULL,
                    user_json TEXT NOT NULL, expires_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS attempts_expiry ON login_attempts(expires_at);
                CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
            """)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def clean_expired(self, db: sqlite3.Connection) -> None:
        db.execute("DELETE FROM login_attempts WHERE expires_at <= ?", (self.clock(),))
        db.execute("DELETE FROM sessions WHERE expires_at <= ?", (self.clock(),))

    def start_login(self, browser: str, return_to: str) -> tuple[str, str]:
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        with self.connection() as db:
            self.clean_expired(db)
            db.execute("INSERT INTO login_attempts VALUES (?, ?, ?, ?, ?, ?)", (
                digest(state), self.app_id, digest(browser), verifier, return_to, self.clock() + 300,
            ))
        return state, verifier

    def consume_login(self, state: str, browser: str) -> tuple[str, str] | None:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT verifier, return_to FROM login_attempts
                WHERE state_hash = ? AND browser_hash = ? AND app_id = ? AND expires_at > ?
            """, (digest(state), digest(browser), self.app_id, self.clock())).fetchone()
            if row:
                db.execute("DELETE FROM login_attempts WHERE state_hash = ?", (digest(state),))
        return row

    def create_session(self, user: dict[str, str], ttl: int) -> str:
        token = secrets.token_urlsafe(32)
        with self.connection() as db:
            self.clean_expired(db)
            db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (
                digest(token), self.app_id, json.dumps(user, ensure_ascii=False), self.clock() + ttl,
            ))
        return token

    def user(self, token: str) -> dict[str, str] | None:
        if not token or len(token) > 128:
            return None
        with self.connection() as db:
            row = db.execute("""
                SELECT user_json FROM sessions
                WHERE token_hash = ? AND app_id = ? AND expires_at > ?
            """, (digest(token), self.app_id, self.clock())).fetchone()
        return json.loads(row[0]) if row else None

    def revoke(self, token: str) -> None:
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ? AND app_id = ?", (digest(token), self.app_id))
