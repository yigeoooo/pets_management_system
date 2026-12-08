"""Generate the standalone PostgreSQL installer and apply the same SQL from Python."""

import argparse
from hashlib import sha256
from pathlib import Path

import psycopg

from . import ROOT, configuration, db_options

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
INSTALLER = ROOT / "init.sql"


def render_sql():
    sections = [
        """-- 毛茸邻里 PostgreSQL 初始化脚本。在已创建的项目数据库内执行整个文件。
-- 由 backend/migrations 生成；已有数据保留，校验失败时整次执行回滚。
BEGIN;
SET LOCAL search_path = public;
SELECT pg_advisory_xact_lock(571032303);
CREATE TABLE IF NOT EXISTS schema_migrations (
    name text PRIMARY KEY,
    checksum text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now()
);"""
    ]
    for path in sorted(MIGRATIONS.glob("*.sql")):
        source = path.read_bytes()
        name = path.name.replace("'", "''")
        checksum = sha256(source).hexdigest()
        sections.append(f"""-- {name}
DO $pet_migration$
BEGIN
    IF EXISTS (SELECT FROM schema_migrations WHERE name = '{name}' AND checksum <> '{checksum}') THEN
        RAISE EXCEPTION 'Migration checksum mismatch: {name}';
    END IF;
    IF NOT EXISTS (SELECT FROM schema_migrations WHERE name = '{name}') THEN
{source.decode().rstrip()}

        INSERT INTO schema_migrations(name, checksum) VALUES ('{name}', '{checksum}');
    END IF;
END
$pet_migration$;""")
    return "\n\n".join([*sections, "COMMIT;\n"])


def migrate(config):
    with psycopg.connect(**db_options(config), autocommit=True) as connection:
        connection.execute(render_sql())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--export", action="store_true", help="regenerate the repository init.sql"
    )
    if parser.parse_args().export:
        INSTALLER.write_text(render_sql(), encoding="utf-8")
    else:
        migrate(configuration())
