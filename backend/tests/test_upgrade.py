from hashlib import sha256

import psycopg
import pytest

from pets import db_options
from pets.migrate import INSTALLER, MIGRATIONS


def test_upgrade_preserves_old_listing_and_refuses_changed_migration(
    temporary_database,
):
    source = MIGRATIONS / "001_initial.sql"
    with (
        temporary_database() as config,
        psycopg.connect(**db_options(config), autocommit=True) as conn,
    ):
        conn.execute(source.read_text())
        conn.execute("""CREATE TABLE schema_migrations (
            name text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now()
        )""")
        conn.execute(
            "INSERT INTO schema_migrations(name, checksum) VALUES (%s, %s)",
            (source.name, sha256(source.read_bytes()).hexdigest()),
        )
        conn.execute("""INSERT INTO users(openid) VALUES ('old_user'),('interested');
            INSERT INTO pets(name,species_code,sex) VALUES ('汤圆','cat','unknown');
            INSERT INTO posts(author_id, kind, title) VALUES (1,'adoption','汤圆');
            INSERT INTO adoption_listings(post_id,pet_id,city,requirements,status) VALUES (1,1,'上海','','completed');
            INSERT INTO adoption_applications(post_id,applicant_id,introduction,status) VALUES (1,2,'已交接','completed');""")
        conn.execute(INSTALLER.read_text())
        assert conn.execute(
            "SELECT status,pet_id FROM adoption_listings"
        ).fetchone() == {"status": "adopted", "pet_id": 1}
        assert (
            conn.execute(
                "SELECT applicant_id FROM legacy_adoption_applications"
            ).fetchone()["applicant_id"]
            == 2
        )
        conn.execute(
            "UPDATE schema_migrations SET checksum='changed' WHERE name=%s",
            (source.name,),
        )
        with pytest.raises(psycopg.errors.RaiseException, match="checksum mismatch"):
            conn.execute(INSTALLER.read_text())
        conn.execute("ROLLBACK")
        assert conn.execute("SELECT count(*) AS n FROM posts").fetchone()["n"] == 1
