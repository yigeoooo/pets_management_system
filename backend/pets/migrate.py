"""Apply pending PostgreSQL migrations in one transaction."""

from hashlib import sha256
from pathlib import Path

import psycopg

from . import ROOT, configuration, db_options

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
INSTALLER = ROOT / "init.sql"


def migrate(config):
    with psycopg.connect(**db_options(config)) as connection:
        connection.execute(
            """SET LOCAL search_path = public;
            SELECT pg_advisory_xact_lock(571032303);
            CREATE TABLE IF NOT EXISTS schema_migrations (
                name text PRIMARY KEY,
                checksum text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now()
            );"""
        )
        for path in sorted(MIGRATIONS.glob("*.sql")):
            source = path.read_bytes()
            name = path.name
            row = connection.execute(
                "SELECT checksum FROM schema_migrations WHERE name = %s",
                (name,),
            ).fetchone()
            checksum = sha256(source).hexdigest()
            if row:
                if row["checksum"] != checksum:
                    raise RuntimeError(f"Migration checksum mismatch: {name}")
                continue
            connection.execute(source.decode("utf-8"))
            connection.execute(
                "INSERT INTO schema_migrations(name, checksum) VALUES (%s, %s)",
                (name, checksum),
            )


if __name__ == "__main__":
    migrate(configuration())
