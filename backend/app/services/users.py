from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.security import hash_password
from app.models import User, UserRole
from app.schemas.user import RegisterRequest, UserCreate, UserUpdate
from app.services import pets, reminders, specialization
from app.services.common import UK, paginate, sort_by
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
    sort: str | None = None,
    order: str = "asc",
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
    if sort is not None:
        key, nulls_last = _user_sort_key(sort)
        query = sort_by(query, key, order, User.id, nulls_last=nulls_last)
    return paginate(db, query, limit, offset)


def _user_sort_key(sort: str):
    """Ключ і чи ставити порожні в кінець. Роль і доступ — за українською назвою, як в інтерфейсі."""
    if sort == "name":
        return User.full_name.collate(UK), False
    if sort == "phone":
        return User.phone, True
    if sort == "role":  # Адміністратор, Власник, Лікар
        return case((User.role == UserRole.ADMIN, 0), (User.role == UserRole.OWNER, 1), else_=2), False
    # Активний, Деактивовано власником, Заблокований, Знеособлений
    return case(
        (User.anonymized_at.is_not(None), 3),
        (User.deactivated_at.is_not(None), 1),
        (User.is_active, 0),
        else_=2,
    ), False


def list_vets(
    db: Session,
    actor: User,
    *,
    service_id: int | None = None,
    pet_id: int | None = None,
    include_blocked: bool = False,
    limit: int,
    offset: int,
):
    """Активні лікарі для запису на прийом; з `service_id` і `pet_id` — лише ті, хто надає послугу й приймає вид.

    `include_blocked` — ще й заблоковані: щоб показати ім'я автора старого запису.
    """
    query = select(User).where(User.role == UserRole.VET).order_by(User.id)
    if not include_blocked:
        query = query.where(User.is_active)
    pet = pets.get_pet(db, actor, pet_id, booking=True) if pet_id is not None else None
    query = specialization.vets_filter(query, service_id=service_id, pet=pet)
    return paginate(db, query, limit, offset)


def public_vets(db: Session) -> list[User]:
    """Активні лікарі для лендингу (схема віддає лише ім'я, спеціалізацію, послуги й види тварин)."""
    query = select(User).where(User.role == UserRole.VET, User.is_active).order_by(User.id)
    return list(db.scalars(query.options(selectinload(User.provided_services))))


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
    user = create_user(
        db,
        email=data.email,
        password=data.password,
        full_name=data.full_name,
        role=data.role,
        phone=data.phone,
    )
    if data.role == UserRole.VET:
        user.specialization = data.specialization
    elif data.specialization:
        raise InvalidDataError("Спеціалізація задається лише лікарю")
    specialization.assign(db, user, service_ids=data.service_ids, species=data.vet_species)
    return user


def update_user(db: Session, actor: User, user_id: int, data: UserUpdate) -> User:
    user = get_user(db, user_id)
    if user.id == actor.id and data.is_active is False:
        raise InvalidDataError("Не можна деактивувати власний обліковий запис")
    if user.role == UserRole.ADMIN and data.is_active is False:
        raise InvalidDataError("Адміністратора не можна деактивувати")
    if user.anonymized_at is not None:
        raise ConflictError("Акаунт знеособлено: змінити чи відновити його не можна")
    if user.role != UserRole.VET and data.specialization:
        raise InvalidDataError("Спеціалізація задається лише лікарю")
    was_active = user.is_active
    specialization.assign(db, user, service_ids=data.service_ids, species=data.vet_species)
    for name, value in data.model_dump(exclude_unset=True, exclude={"service_ids", "vet_species"}).items():
        setattr(user, name, value)
    if user.is_active:
        user.deactivated_at = None
    db.flush()
    if user.role == UserRole.OWNER and user.is_active != was_active:
        # заблокований нагадувань не отримує, відновлений — знову отримує
        reminders.sync_owner(db, user)
    return user
