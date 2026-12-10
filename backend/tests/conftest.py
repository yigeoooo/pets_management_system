from io import BytesIO
from uuid import uuid4

import psycopg
import pytest
from PIL import Image
from psycopg import sql

from pets import configuration, create_app, db_options
from pets.migrate import INSTALLER
from pets.services.media import storage


@pytest.fixture(scope="session")
def temporary_database():
    from contextlib import contextmanager

    return contextmanager(create_database)


def create_database():
    config = configuration("local")
    assert config["POSTGRES_HOST"] in ("localhost", "127.0.0.1")
    suffix = uuid4().hex
    config.update(
        TESTING=True,
        POSTGRES_DB="pet_test_" + suffix,
        MINIO_BUCKET="pet-test-" + suffix,
        LOCAL_LOGIN="true",
    )
    options = db_options(config)
    with psycopg.connect(**{**options, "dbname": "postgres"}, autocommit=True) as admin:
        name = sql.Identifier(options["dbname"])
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
        try:
            yield config
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(name))


class Actor:
    def __init__(self, app):
        self.client = app.test_client()
        self.name = uuid4().hex[:12]
        result = self.client.post("/api/auth/login", json={"local_name": self.name})
        assert result.status_code == 200
        self.id = result.json["user_id"]
        self.headers = {"Authorization": "Bearer " + result.json["token"]}

    def call(self, method, path, data=None, status=None):
        r = self.client.open(
            "/api" + path, method=method, json=data, headers=self.headers
        )
        assert r.status_code in ((status,) if status else (200, 201, 204)), (
            path,
            r.status_code,
            r.data,
        )
        return r.get_json(silent=True)

    def photo(self):
        stream = BytesIO()
        Image.new("RGB", (12, 8), "pink").save(stream, format="PNG")
        stream.seek(0)
        response = self.client.post(
            "/api/media", headers=self.headers, data={"file": (stream, "cat.png")}
        )
        assert response.status_code == 201, response.data
        assert self.client.get(response.json["url"]).mimetype == "image/jpeg"
        return response.json["id"]


@pytest.fixture
def actors(app):
    return Actor(app), Actor(app), Actor(app)


@pytest.fixture(scope="session")
def app(temporary_database):
    with temporary_database() as config:
        with psycopg.connect(**db_options(config), autocommit=True) as conn:
            conn.execute(INSTALLER.read_text(encoding="utf-8"))
        app = create_app(config)
        with app.app_context():
            client, bucket = storage()
        client.make_bucket(bucket)
        try:
            yield app
        finally:
            app.extensions["engine"].dispose()
            for obj in client.list_objects(bucket, recursive=True):
                client.remove_object(bucket, obj.object_name)
            client.remove_bucket(bucket)
