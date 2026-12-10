from hashlib import sha256

import psycopg
import pytest

from pets import db_options
from pets.migrate import MIGRATIONS, migrate


def test_upgrade_preserves_old_listing_and_refuses_changed_migration(
    temporary_database,
):
    source = MIGRATIONS / "001_initial.sql"
    with (
        temporary_database() as config,
        psycopg.connect(**db_options(config), autocommit=True) as conn,
    ):
        conn.execute(source.read_text(encoding="utf-8"))
        conn.execute("""CREATE TABLE schema_migrations (
            name text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now()
        )""")
        conn.execute(
            "INSERT INTO schema_migrations(name, checksum) VALUES (%s, %s)",
            (source.name, sha256(source.read_bytes()).hexdigest()),
        )
        conn.execute("""INSERT INTO users(openid) VALUES ('old_user'),('interested');
            INSERT INTO friendships(user_low,user_high,requester_id,status) VALUES (1,2,1,'accepted');
            INSERT INTO pets(name,species_code,sex) VALUES ('汤圆','cat','unknown');
            INSERT INTO posts(author_id, kind, title) VALUES (1,'adoption','汤圆');
            INSERT INTO adoption_listings(post_id,pet_id,city,requirements,status) VALUES (1,1,'上海','','completed');
            INSERT INTO adoption_applications(post_id,applicant_id,introduction,status) VALUES (1,2,'已交接','completed');""")
        migrate(config)
        assert [(r["follower_id"], r["followed_id"]) for r in conn.execute(
            "SELECT follower_id, followed_id FROM user_follows ORDER BY follower_id"
        )] == [(1, 2), (2, 1)]
        assert len({r["account_number"] for r in conn.execute("SELECT account_number FROM users")}) == 2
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
        with pytest.raises(RuntimeError, match="checksum mismatch"):
            migrate(config)
        assert conn.execute("SELECT count(*) AS n FROM posts").fetchone()["n"] == 1


def test_image_timeout_upgrade_recovers_only_unresolved_timeouts(temporary_database):
    with (
        temporary_database() as config,
        psycopg.connect(**db_options(config), autocommit=True) as conn,
    ):
        conn.execute("""CREATE TABLE schema_migrations (
            name text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now()
        )""")
        for path in sorted(MIGRATIONS.glob("00[1-4]_*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute(
                "INSERT INTO schema_migrations(name, checksum) VALUES (%s, %s)",
                (path.name, sha256(path.read_bytes()).hexdigest()),
            )
        conn.execute("""INSERT INTO users(openid) VALUES ('author');
            INSERT INTO posts(author_id, kind, title, published_no)
            VALUES (1,'share','',0), (1,'share','',0);
            INSERT INTO post_submissions(post_id,version,title,body,city,requirements,state,reason)
            VALUES (1,1,'a','','','','review','微信检测超时，请人工复核'),
                   (2,1,'b','','','','review','微信建议人工复核');""")
        conn.execute("""INSERT INTO media(id,uploader_id,content_type,byte_size)
            VALUES ('00000000-0000-0000-0000-000000000001',1,'image/jpeg',1);
            INSERT INTO submission_media(submission_id,position,media_id,trace_id)
            SELECT s.id,0,m.id,'trace-' || s.id FROM post_submissions s CROSS JOIN media m;""")
        migrate(config)
        assert conn.execute(
            "SELECT state FROM post_submissions ORDER BY id"
        ).fetchall() == [{"state": "waiting"}, {"state": "review"}]
        assert conn.execute("SELECT max(published_no) AS v FROM posts").fetchone()["v"] == 0


def test_upgrade_resumes_first_round_timeout_after_005(temporary_database):
    with temporary_database() as config, psycopg.connect(**db_options(config), autocommit=True) as conn:
        migrate(config)
        # Recreate the state of a database immediately before the recovery migration.
        conn.execute("DELETE FROM schema_migrations WHERE name IN ('013_resume_legacy_image_timeouts.sql', '014_resume_unsubmitted_image_timeouts.sql')")
        author = conn.execute("INSERT INTO users(openid) VALUES ('probe') RETURNING id").fetchone()["id"]
        media = conn.execute("""
            INSERT INTO media(id,uploader_id,content_type,byte_size)
            VALUES ('00000000-0000-0000-0000-000000000033',%s,'image/jpeg',1) RETURNING id
        """, (author,)).fetchone()["id"]
        cases = [
            ("微信检测超时，请人工复核", None, 1, True, "waiting"),
            ("微信检测超时，请人工复核", None, 3, False, "pending"),
            ("微信建议人工复核", "review", 1, False, "review"),
            ("微信检测超时，请人工复核", "risky", 1, False, "review"),
            ("微信检测超时，请人工复核", None, 10, False, "review"),
        ]
        for reason, verdict, attempts, traced, _ in cases:
            post = conn.execute("INSERT INTO posts(author_id,kind,title,published_no) VALUES (%s,'share','',0) RETURNING id", (author,)).fetchone()["id"]
            draft = conn.execute("""
                INSERT INTO post_submissions(post_id,version,title,body,city,requirements,state,reason,attempts)
                VALUES (%s,1,'test','','','','review',%s,%s) RETURNING id
            """, (post, reason, attempts)).fetchone()["id"]
            conn.execute("INSERT INTO submission_media VALUES (%s,0,%s,%s,%s)", (draft, media, str(draft) if traced else None, verdict))
        migrate(config)
        rows = conn.execute("SELECT state,attempts FROM post_submissions ORDER BY id").fetchall()
        assert [(r["state"], r["attempts"]) for r in rows] == [(state, n) for _, _, n, _, state in cases]
