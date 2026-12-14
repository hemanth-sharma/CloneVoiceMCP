"""SQLite repositories: durable jobs and profiles behind the same ports.

One connection per thread (uvicorn runs sync handlers in a threadpool),
WAL mode, and a partial unique index for idempotency keys. Timestamps are
stored as ISO-8601 UTC strings, which sort correctly for range queries.
"""

import sqlite3
import threading
from pathlib import Path

from voicemcp.domain.models import CloneJob, JobStatus, VoiceProfile
from voicemcp.domain.state import TERMINAL_STATUSES

_SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    sample_key TEXT NOT NULL,
    sample_duration_s REAL NOT NULL,
    created_at TEXT NOT NULL,
    consent_confirmed INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    idempotency_key TEXT,
    audio_id TEXT,
    error_code TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_idempotency
    ON jobs(idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class _SqliteBase:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._local = threading.local()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._conn()
        conn.executescript(_SCHEMA)
        conn.commit()

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self._db_path, timeout=30)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self._local.conn = conn
        return conn


class SqliteProfileRepository(_SqliteBase):
    def add(self, profile: VoiceProfile) -> None:
        self._conn().execute(
            "INSERT OR REPLACE INTO profiles VALUES (?, ?, ?, ?, ?, ?)",
            (
                profile.id,
                profile.sample_key,
                profile.sample_duration_s,
                profile.created_at.isoformat(),
                int(profile.consent_confirmed),
                int(profile.active),
            ),
        )
        self._conn().commit()

    def get(self, profile_id: str) -> VoiceProfile | None:
        row = self._conn().execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return self._to_profile(row) if row else None

    def get_active(self) -> VoiceProfile | None:
        row = (
            self._conn()
            .execute("SELECT * FROM profiles WHERE active = 1 ORDER BY created_at DESC LIMIT 1")
            .fetchone()
        )
        return self._to_profile(row) if row else None

    def set_active(self, profile_id: str) -> None:
        conn = self._conn()
        conn.execute("UPDATE profiles SET active = 0 WHERE active = 1")
        conn.execute("UPDATE profiles SET active = 1 WHERE id = ?", (profile_id,))
        conn.commit()

    def delete(self, profile_id: str) -> VoiceProfile | None:
        profile = self.get(profile_id)
        if profile:
            self._conn().execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
            self._conn().commit()
        return profile

    def find_older_than(self, cutoff_iso: str) -> list[VoiceProfile]:
        rows = (
            self._conn()
            .execute("SELECT * FROM profiles WHERE created_at < ?", (cutoff_iso,))
            .fetchall()
        )
        return [self._to_profile(row) for row in rows]

    @staticmethod
    def _to_profile(row: sqlite3.Row) -> VoiceProfile:
        from datetime import datetime

        return VoiceProfile(
            id=row["id"],
            sample_key=row["sample_key"],
            sample_duration_s=row["sample_duration_s"],
            created_at=datetime.fromisoformat(row["created_at"]),
            consent_confirmed=bool(row["consent_confirmed"]),
            active=bool(row["active"]),
        )


class SqliteJobRepository(_SqliteBase):
    def add(self, job: CloneJob) -> None:
        self._conn().execute(
            "INSERT OR REPLACE INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            self._job_row(job),
        )
        self._conn().commit()

    def get(self, job_id: str) -> CloneJob | None:
        row = self._conn().execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._to_job(row) if row else None

    def save(self, job: CloneJob) -> None:
        self.add(job)

    def find_by_idempotency_key(self, key: str) -> CloneJob | None:
        row = (
            self._conn().execute("SELECT * FROM jobs WHERE idempotency_key = ?", (key,)).fetchone()
        )
        return self._to_job(row) if row else None

    def delete(self, job_id: str) -> None:
        self._conn().execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        self._conn().commit()

    def find_purgeable(self, older_than: str) -> list[CloneJob]:
        """Terminal jobs whose audio is older than the given ISO timestamp."""
        statuses = ",".join("?" for _ in TERMINAL_STATUSES)
        rows = (
            self._conn()
            .execute(
                f"SELECT * FROM jobs WHERE status IN ({statuses}) "
                "AND audio_id IS NOT NULL AND updated_at < ?",
                ([s.value for s in TERMINAL_STATUSES] + [older_than]),
            )
            .fetchall()
        )
        return [self._to_job(row) for row in rows]

    @staticmethod
    def _job_row(job: CloneJob) -> tuple:
        return (
            job.id,
            job.profile_id,
            job.text,
            job.status.value,
            job.attempts,
            job.idempotency_key,
            job.audio_id,
            job.error_code,
            job.error_message,
            job.created_at.isoformat(),
            job.updated_at.isoformat(),
        )

    @staticmethod
    def _to_job(row: sqlite3.Row) -> CloneJob:
        from datetime import datetime

        return CloneJob(
            id=row["id"],
            profile_id=row["profile_id"],
            text=row["text"],
            status=JobStatus(row["status"]),
            attempts=row["attempts"],
            idempotency_key=row["idempotency_key"],
            audio_id=row["audio_id"],
            error_code=row["error_code"],
            error_message=row["error_message"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )


class SqliteMetaStore(_SqliteBase):
    def get(self, key: str) -> str | None:
        row = self._conn().execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set(self, key: str, value: str) -> None:
        self._conn().execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
            (key, value),
        )
        self._conn().commit()
