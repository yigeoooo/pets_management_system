from sqlalchemy import delete, select
from sqlalchemy.orm import Session


class Repository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, model, key, *, lock=False):
        return self.session.get(model, key, with_for_update=lock)

    def refresh(self, item):
        self.session.refresh(item)

    def remove(self, model, key):
        item = self.get(model, key)
        if item is not None:
            self.session.delete(item)

    def owns_media(self, user, ids):
        from ..models import Media

        return set(
            self.session.scalars(
                select(Media.id).where(Media.uploader_id == user, Media.id.in_(ids))
            )
        ) == set(ids)

    def add(self, model, **fields):
        item = model(**fields)
        self.session.add(item)
        self.session.flush()
        return item

    def photos(self, model, parent, ids):
        groups = {}
        if ids:
            query = (
                select(parent, model.media_id)
                .where(parent.in_(ids))
                .order_by(parent, model.position)
            )
            for key, media_id in self.session.execute(query):
                groups.setdefault(key, []).append(media_id)
        return groups

    def replace_photos(self, model, parent, key, ids):
        self.session.execute(delete(model).where(parent == key))
        self.session.add_all(
            [
                model(**{parent.key: key}, position=i, media_id=media_id)
                for i, media_id in enumerate(ids)
            ]
        )


def fields(record, *names):
    return {name: getattr(record, name) for name in names}
