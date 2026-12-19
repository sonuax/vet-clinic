from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import User, UserRole
from app.schemas.user import RegisterRequest, UserCreate, UserUpdate
from app.services.common import apply_changes, paginate
from app.services.errors import ConflictError, InvalidDataError, NotFoundError


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Користувача не знайдено")
    return user


def list_users(
    db: Session,
    *,
    role: UserRole | None,
    is_active: bool | None,
    search: str | None,
    limit: int,
    offset: int,
):
    query = select(User).order_by(User.id)
    if role is not None:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    if search:
        query = query.where(
            or_(
                User.full_name.icontains(search, autoescape=True),
                User.email.icontains(search, autoescape=True),
            )
        )
    return paginate(db, query, limit, offset)


def list_vets(db: Session, *, limit: int, offset: int):
    """Активні лікарі: потрібні власнику для запису на прийом."""
    return list_users(
        db, role=UserRole.VET, is_active=True, search=None, limit=limit, offset=offset
    )


def create_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    role: UserRole,
    phone: str | None = None,
) -> User:
    """Додає користувача в сесію; commit виконує той, хто викликає."""
    if get_by_email(db, email) is not None:
        raise ConflictError("Користувач із таким email уже існує")
    user = User(
        email=normalize_email(email),
        hashed_password=hash_password(password),
        full_name=full_name,
        phone=phone,
        role=role,
    )
    db.add(user)
    db.flush()
    return user


def register_owner(db: Session, data: RegisterRequest) -> User:
    return create_user(db, **data.model_dump(), role=UserRole.OWNER)


def create_by_admin(db: Session, data: UserCreate) -> User:
    return create_user(db, **data.model_dump())


def update_user(db: Session, actor: User, user_id: int, data: UserUpdate) -> User:
    user = get_user(db, user_id)
    if user.id == actor.id and data.is_active is False:
        raise InvalidDataError("Не можна деактивувати власний обліковий запис")
    apply_changes(user, data)
    db.flush()
    return user
