import logging
import os
from datetime import date, datetime
from pathlib import Path
from time import monotonic

from dotenv import dotenv_values
from flask import Flask, g, request
from flask.json.provider import DefaultJSONProvider
from psycopg.rows import dict_row

from .database import engine_for

ROOT = Path(__file__).resolve().parents[2]


class JsonProvider(DefaultJSONProvider):
    @staticmethod
    def default(value):
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        return DefaultJSONProvider.default(value)


def configuration(environment=None):
    environment = environment or os.environ.get("APP_ENV", "local")
    if environment not in {"local", "dev"}:
        raise ValueError("APP_ENV must be local or dev")
    return {
        **dotenv_values(ROOT / f".env.{environment}"),
        **os.environ,
        "APP_ENV": environment,
    }


def db_options(config):
    if not config.get("POSTGRES_DB"):
        raise RuntimeError("POSTGRES_DB is required")
    return {
        "host": config.get("POSTGRES_HOST", "127.0.0.1"),
        "port": int(config.get("POSTGRES_PORT", "5432")),
        "dbname": config["POSTGRES_DB"],
        "user": config.get("POSTGRES_USER", "root"),
        "password": config.get("POSTGRES_PASSWORD"),
        "sslmode": config.get("POSTGRES_SSLMODE", "prefer"),
        "connect_timeout": 5,
        "row_factory": dict_row,
    }


def create_app(overrides=None):
    from .routes.accounts import accounts
    from .routes.content import content
    from .routes.messaging import messaging
    from .routes.moderation import moderation
    from .routes.resources import resources
    from .routes.social import social
    from .routes.wechat import wechat
    from .support import ApiError

    config = {**configuration(), **(overrides or {})}
    app = Flask(__name__)
    app.json = JsonProvider(app)
    app.config.update(config)
    app.config["SECRET_KEY"] = config.get("APP_SECRET_KEY")
    if len(app.secret_key or "") < 32:
        raise RuntimeError("APP_SECRET_KEY must contain at least 32 characters")
    app.config["MAX_CONTENT_LENGTH"] = 9 * 1024 * 1024
    app.extensions["engine"] = engine_for(db_options(config))

    app.logger.setLevel(logging.INFO)

    @app.before_request
    def start_timer():
        g.request_started = monotonic()

    @app.after_request
    def log_request(response):
        app.logger.info(
            "method=%s route=%s status=%d elapsed_ms=%.1f",
            request.method,
            request.url_rule.rule if request.url_rule else "<unmatched>",
            response.status_code,
            (monotonic() - g.request_started) * 1000,
        )
        return response

    @app.after_request
    def commit(response):
        if "session" in g and response.status_code < 400:
            g.session.commit()
        return response

    @app.teardown_appcontext
    def release(_error):
        if "session" in g:
            g.session.close()

    @app.errorhandler(ApiError)
    def api_error(error):
        return {"error": str(error)}, error.status

    @app.errorhandler(413)
    def file_too_large(_error):
        return {"error": "上传图片不能超过 8 MB"}, 413

    @app.get("/api/health")
    def health():
        from sqlalchemy import literal, select

        from .database import session

        session().scalar(select(literal(1)))
        return {"status": "ok", "environment": config["APP_ENV"]}

    for blueprint in (
        accounts,
        resources,
        content,
        social,
        messaging,
        moderation,
        wechat,
    ):
        app.register_blueprint(blueprint, url_prefix="/api")
    return app
