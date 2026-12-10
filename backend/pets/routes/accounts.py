from flask import Blueprint, g, request

from ..database import session
from ..repositories.accounts import AccountRepository
from ..repositories.content import ContentRepository
from ..models import Profile
from ..services.accounts import Accounts
from ..services.subscriptions import authorize, templates
from ..support import authenticated, body, cursor, optional_authenticated, present, string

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
    profile["reminder_templates"] = {kind: item["id"] for kind, item in templates().items()}
    profile["ban_reason"] = session().get(User, g.user_id).ban_reason
    return present([profile])[0]


@accounts.put("/me")
@authenticated
def update_me():
    profile = service().edit(g.user_id, body())
    return present([profile])[0]


@accounts.put("/me/visibility")
@authenticated
def update_visibility():
    return present([service().visibility(g.user_id, body())])[0]


@accounts.post("/me/subscriptions")
@authenticated
def subscribe():
    authorize(g.user_id, body().get("templates"))
    return "", 204


@accounts.get("/users")
@authenticated
def search_users():
    return {
        "items": present(
            service().search(g.user_id, string(request.args, "q", 30, True))
        )
    }


@accounts.get("/users/<int:user_id>")
@optional_authenticated
def public_profile(user_id):
    profile = present([service().public(g.user_id, user_id)])[0]
    owner = g.user_id == user_id
    if request.args.get("include") == "pets" and (owner or profile["pets_public"]):
        pets = present(ContentRepository(session()).pets(user_id))
        public_fields = ("id", "name", "species", "breed", "sex", "birth_date", "description", "images")
        profile["pets"] = [{field: pet[field] for field in public_fields} for pet in pets]
    return profile


@accounts.get("/users/<int:user_id>/posts")
@optional_authenticated
def public_user_posts(user_id):
    from .content import page
    return page(ContentRepository(session()).posts(g.user_id, author_id=user_id, before=cursor(), limit=30))


@accounts.get("/users/<int:user_id>/history")
@optional_authenticated
def public_user_history(user_id):
    profile = session().get(Profile, user_id)
    if not profile or (g.user_id != user_id and not profile.history_public):
        return {"items": []}
    from .content import history_page
    return history_page(user_id, g.user_id)
