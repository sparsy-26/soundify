"""Accès Postgres minimal + migrations SQL versionnées."""
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import settings

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


@contextmanager
def connect(url: str | None = None):
    conn = psycopg.connect(url or settings.database_url, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def migrate(url: str | None = None) -> list[str]:
    applied = []
    with connect(url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, at TIMESTAMPTZ DEFAULT now())")
        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if f.name in done:
                continue
            conn.execute(f.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
            applied.append(f.name)
    return applied


SOUND_COLUMNS = (
    "slug", "title", "description", "tags", "duration_ms", "license", "license_url", "author",
    "author_url", "attribution", "source", "source_id", "source_url", "license_proof", "status",
    "quarantine_reason", "sha256_original", "sha256_normalized", "fingerprint", "loudness_lufs",
    "true_peak_db", "peaks",
)


def insert_sound(conn, row: dict) -> dict:
    vals = []
    for c in SOUND_COLUMNS:
        v = row.get(c)
        if c in ("license_proof", "peaks"):
            v = Jsonb(v)
        vals.append(v)
    cols = ", ".join(SOUND_COLUMNS)
    ph = ", ".join(["%s"] * len(SOUND_COLUMNS))
    return conn.execute(f"INSERT INTO sounds ({cols}) VALUES ({ph}) RETURNING *", vals).fetchone()


def slug_exists(conn, slug: str) -> bool:
    return conn.execute("SELECT 1 FROM sounds WHERE slug=%s", (slug,)).fetchone() is not None


def log_ingest(conn, source: str, source_id: str, outcome: str, reason: str | None = None):
    conn.execute("INSERT INTO ingest_log (source, source_id, outcome, reason) VALUES (%s,%s,%s,%s)",
                 (source, source_id, outcome, reason))
