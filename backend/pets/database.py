from flask import current_app, g
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session


def engine_for(options):
    url = URL.create(
        "postgresql+psycopg",
        username=options["user"],
        password=options["password"],
        host=options["host"],
        port=options["port"],
        database=options["dbname"],
    )
    return create_engine(
        url,
        connect_args={"sslmode": options["sslmode"], "connect_timeout": 5},
        pool_size=4,
        max_overflow=4,
        pool_timeout=5,
        pool_pre_ping=True,
    )


def session():
    if "session" not in g:
        g.session = Session(current_app.extensions["engine"])
    return g.session
