from flask import Blueprint, g, request

from ..database import session
from ..repositories.accounts import AccountRepository
from ..services.accounts import Accounts
from ..support import authenticated, body, present, string

accounts = Blueprint("accounts", __name__)


def service():
    return Accounts(AccountRepository(session()))


@accounts.post("/auth/login")
def login():
    return service().login(body())


@accounts.post("/auth/logout")
@authenticated
def logout():
    service().logout(g.session_token)
    return "", 204


@accounts.get("/me")
@authenticated
def me():
    profile = service().profile(g.user_id)
    from ..models import User
    from ..services.moderation import is_admin

    profile["can_moderate"] = is_admin(g.user_id)
    profile["ban_reason"] = session().get(User, g.user_id).ban_reason
    return present([profile])[0]


@accounts.put("/me")
@authenticated
def update_me():
    return present([service().edit(g.user_id, body())])[0]


@accounts.get("/users")
@authenticated
def search_users():
    return {
        "items": present(
            service().search(g.user_id, string(request.args, "q", 30, True))
        )
    }


@accounts.get("/users/<int:user_id>")
@authenticated
def public_profile(user_id):
    return present([service().public(g.user_id, user_id)])[0]
