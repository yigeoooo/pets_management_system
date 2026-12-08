"""Grant or revoke privileges for an existing, verified login in this environment."""

import argparse

from . import create_app
from .database import session
from .models import User


def set_role(user_id, grant):
    user = session().get(User, user_id, with_for_update=True)
    if not user:
        raise ValueError("找不到该用户，请先在同一环境登录")
    from flask import current_app

    if grant and (
        user.ban_reason
        or (
            current_app.config["APP_ENV"] != "local"
            and user.openid.startswith("local:")
        )
    ):
        raise ValueError("该账户无法授权")
    user.moderator = grant
    session().commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["grant", "revoke"])
    parser.add_argument("user_id", type=int)
    args = parser.parse_args()
    with create_app().app_context():
        set_role(args.user_id, args.action == "grant")
        print("管理员身份已更新")
