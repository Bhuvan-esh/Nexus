import os
import sqlite3
import logging
import asyncio
from datetime import datetime
from typing import Optional, List, Dict, Any
from app.core.config import settings

logger = logging.getLogger("nexus.database")

SCHEMA_SQL_SQLITE = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    hashed_password TEXT,
    full_name TEXT,
    is_active INTEGER DEFAULT 1,
    is_verified INTEGER DEFAULT 0,
    avatar_url TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_verifications (
    token TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_history (
    id TEXT PRIMARY KEY,
    user_id TEXT,
    session_id TEXT,
    input_text TEXT NOT NULL,
    transliterated_text TEXT NOT NULL,
    confidence REAL,
    confidence_tier TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_phrases (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    kannada_text TEXT NOT NULL,
    english_text TEXT NOT NULL,
    category TEXT DEFAULT 'general',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback_quarantine (
    id TEXT PRIMARY KEY,
    tracking_id TEXT UNIQUE NOT NULL,
    user_id TEXT,
    session_id TEXT,
    input_text TEXT NOT NULL,
    predicted_text TEXT,
    corrected_text TEXT NOT NULL,
    feedback_type TEXT DEFAULT 'manual_correction',
    category_hint TEXT,
    status TEXT DEFAULT 'quarantined',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id TEXT PRIMARY KEY,
    settings_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

SCHEMA_SQL_PG = """
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(64) PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password TEXT,
    full_name VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    is_verified BOOLEAN DEFAULT FALSE,
    avatar_url TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS email_verifications (
    token VARCHAR(128) PRIMARY KEY,
    email VARCHAR(255) NOT NULL,
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_history (
    id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(64),
    session_id VARCHAR(64),
    input_text TEXT NOT NULL,
    transliterated_text TEXT NOT NULL,
    confidence REAL,
    confidence_tier VARCHAR(32),
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_phrases (
    id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    kannada_text TEXT NOT NULL,
    english_text TEXT NOT NULL,
    category VARCHAR(64) DEFAULT 'general',
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback_quarantine (
    id VARCHAR(64) PRIMARY KEY,
    tracking_id VARCHAR(64) UNIQUE NOT NULL,
    user_id VARCHAR(64),
    session_id VARCHAR(64),
    input_text TEXT NOT NULL,
    predicted_text TEXT,
    corrected_text TEXT NOT NULL,
    feedback_type VARCHAR(64) DEFAULT 'manual_correction',
    category_hint VARCHAR(128),
    status VARCHAR(32) DEFAULT 'quarantined',
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id VARCHAR(64) PRIMARY KEY,
    settings_json TEXT NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);
"""

class DatabaseManager:
    """
    Unified Database Manager.
    Attempts connection to PostgreSQL (via psycopg2) if available.
    Automatically and seamlessly falls back to persistent SQLite with WAL mode.
    """

    def __init__(self):
        self.is_pg: bool = False
        self._pg_conn = None
        self._sqlite_conn: Optional[sqlite3.Connection] = None
        self._initialized: bool = False
        self._lock = asyncio.Lock()

    async def initialize(self):
        if self._initialized:
            return

        # Don't try PG during test runs or if disabled
        if not settings.TESTING:
            try:
                import psycopg2
                import psycopg2.extras
                self._pg_conn = psycopg2.connect(
                    host=settings.POSTGRES_SERVER,
                    port=settings.POSTGRES_PORT,
                    user=settings.POSTGRES_USER,
                    password=settings.POSTGRES_PASSWORD,
                    dbname=settings.POSTGRES_DB,
                    connect_timeout=1
                )
                self._pg_conn.autocommit = True
                self.is_pg = True
                with self._pg_conn.cursor() as cur:
                    cur.execute(SCHEMA_SQL_PG)
                logger.info(f"[Database] Connected to PostgreSQL at {settings.POSTGRES_SERVER}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}")
                self._initialized = True
                return
            except Exception as e:
                logger.info(f"[Database] PostgreSQL unavailable ({e}). Falling back to SQLite.")

        # SQLite Fallback
        db_path = ":memory:" if settings.TESTING else settings.DATABASE_PATH
        self._sqlite_conn = sqlite3.connect(db_path, check_same_thread=False)
        self._sqlite_conn.row_factory = sqlite3.Row
        if db_path != ":memory:":
            try:
                self._sqlite_conn.execute("PRAGMA journal_mode=WAL;")
            except Exception:
                pass
        self._sqlite_conn.executescript(SCHEMA_SQL_SQLITE)
        self._sqlite_conn.commit()
        self.is_pg = False
        self._initialized = True
        logger.info(f"[Database] Initialized SQLite persistence at '{db_path}'.")

    async def close(self):
        async with self._lock:
            if self._pg_conn:
                try:
                    self._pg_conn.close()
                except Exception:
                    pass
                self._pg_conn = None

            if self._sqlite_conn:
                try:
                    self._sqlite_conn.close()
                except Exception:
                    pass
                self._sqlite_conn = None
            self._initialized = False

    async def execute(self, query: str, params: tuple = ()) -> int:
        if not self._initialized:
            await self.initialize()

        async with self._lock:
            if self.is_pg and self._pg_conn:
                # Convert '?' placeholders to '%s' for Postgres
                pg_query = query.replace("?", "%s")
                with self._pg_conn.cursor() as cur:
                    cur.execute(pg_query, params)
                    return cur.rowcount
            else:
                cur = self._sqlite_conn.cursor()
                cur.execute(query, params)
                self._sqlite_conn.commit()
                return cur.rowcount

    async def fetch_one(self, query: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        if not self._initialized:
            await self.initialize()

        async with self._lock:
            if self.is_pg and self._pg_conn:
                import psycopg2.extras
                pg_query = query.replace("?", "%s")
                with self._pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(pg_query, params)
                    row = cur.fetchone()
                    return dict(row) if row else None
            else:
                cur = self._sqlite_conn.cursor()
                cur.execute(query, params)
                row = cur.fetchone()
                return dict(row) if row else None

    async def fetch_all(self, query: str, params: tuple = ()) -> List[Dict[str, Any]]:
        if not self._initialized:
            await self.initialize()

        async with self._lock:
            if self.is_pg and self._pg_conn:
                import psycopg2.extras
                pg_query = query.replace("?", "%s")
                with self._pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(pg_query, params)
                    rows = cur.fetchall()
                    return [dict(r) for r in rows]
            else:
                cur = self._sqlite_conn.cursor()
                cur.execute(query, params)
                rows = cur.fetchall()
                return [dict(r) for r in rows]

db = DatabaseManager()
