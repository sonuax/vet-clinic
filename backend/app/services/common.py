from typing import Any

from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session


# українська абетка (ґ після г, є/і/ї на своїх місцях) — ICU-колація PostgreSQL
UK = "uk-UA-x-icu"


def sort_by(query: Select, key: ColumnElement, order: str, tiebreak: ColumnElement, *, nulls_last: bool = False) -> Select:
    """Сортування за колонкою в обраному напрямку; `tiebreak` (id) — у тому ж напрямку, щоб сторінки не перетасовувались."""
    primary = key.desc() if order == "desc" else key.asc()
    if nulls_last:
        primary = primary.nulls_last()
    return query.order_by(None).order_by(primary, tiebreak.desc() if order == "desc" else tiebreak.asc())


def paginate(db: Session, query: Select, limit: int, offset: int) -> dict[str, Any]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    items = list(db.scalars(query.limit(limit).offset(offset)))
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def apply_changes(obj: object, data: BaseModel, exclude: set[str] | None = None) -> None:
    """Записує в об'єкт лише поля, які клієнт передав явно (крім exclude — службових, без колонки в моделі)."""
    for name, value in data.model_dump(exclude_unset=True, exclude=exclude).items():
        setattr(obj, name, value)
