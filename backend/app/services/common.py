from typing import Any

from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def paginate(db: Session, query: Select, limit: int, offset: int) -> dict[str, Any]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    items = list(db.scalars(query.limit(limit).offset(offset)))
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def apply_changes(obj: object, data: BaseModel) -> None:
    """Записує в об'єкт лише поля, які клієнт передав явно."""
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(obj, name, value)
