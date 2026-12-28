"""Деактивація акаунта власником, запити на видалення даних і знеособлення.

Тварини, прийоми, медичні записи й плани ніколи не видаляються: у користувача лише стираються особисті дані.
"""

import secrets

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.security import hash_password, verify_password
from app.models import Appointment, AppointmentStatus, DeletionRequest, Pet, Reminder, User, UserRole
from app.services import password_reset, reminders, scheduling, telegram
from app.services.common import paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError

DEACTIVATED_REASON = "акаунт деактивовано власником"


def _check_owner(user: User) -> None:
    if user.role != UserRole.OWNER:
        raise ForbiddenError("Дія доступна лише для акаунта власника")


def _check_password(user: User, password: str) -> None:
    if not verify_password(password, user.hashed_password):
        raise InvalidDataError("Неправильний пароль")


def change_password(db: Session, user: User, current: str, new: str) -> None:
    """Зміна пароля будь-якою роллю: старі токени (й інші пристрої) стають недійсними."""
    _check_password(user, current)
    if verify_password(new, user.hashed_password):
        raise InvalidDataError("Новий пароль має відрізнятися від поточного")
    user.hashed_password = hash_password(new)
    user.token_version += 1
    password_reset.clear(user)
    db.flush()


def _future_visits(user_id):
    return (
        Appointment.pet_id.in_(select(Pet.id).where(Pet.owner_id == user_id)),
        Appointment.status == AppointmentStatus.SCHEDULED,
        Appointment.starts_at > scheduling.now(),
    )


def _close_access(db: Session, user: User) -> None:
    """Вхід закрито, усі токени й посилання для відновлення пароля недійсні, Telegram відв'язано, нагадування скасовано."""
    user.is_active = False
    user.token_version += 1
    password_reset.clear(user)
    telegram.disconnect(db, user)
    reminders.sync_owner(db, user)


def deactivate(db: Session, user: User, password: str) -> None:
    _check_owner(user)
    _check_password(user, password)
    visits = list(db.scalars(select(Appointment).where(*_future_visits(user.id)).with_for_update()))
    for appointment in visits:
        appointment.status = AppointmentStatus.CANCELLED
        appointment.cancel_reason = DEACTIVATED_REASON
        appointment.vet_notice = True
    user.deactivated_at = scheduling.now()
    _close_access(db, user)
    for appointment in visits:
        reminders.sync_appointment(db, appointment)
    db.flush()


def _open_request(db: Session, user_id: int) -> DeletionRequest | None:
    return db.scalar(
        select(DeletionRequest).where(DeletionRequest.user_id == user_id, DeletionRequest.resolved_at.is_(None))
    )


def request_deletion(db: Session, user: User, password: str) -> None:
    _check_owner(user)
    _check_password(user, password)
    # блокування користувача: подвійне натискання не створить двох запитів
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    if _open_request(db, user.id) is not None:
        raise ConflictError("Запит на видалення даних уже надіслано")
    db.add(DeletionRequest(user_id=user.id, created_at=scheduling.now()))
    db.flush()
    db.refresh(user)


def withdraw_request(db: Session, user: User) -> None:
    request = _open_request(db, user.id)
    if request is None:
        raise NotFoundError("Відкритого запиту немає")
    db.delete(request)
    db.flush()
    db.refresh(user)


def list_requests(db: Session, limit: int, offset: int) -> dict:
    """Невиконані запити, старіші першими; `future_visits` — скільки запланованих прийомів лишиться в розкладі."""
    query = (
        select(DeletionRequest)
        .where(DeletionRequest.resolved_at.is_(None))
        .options(joinedload(DeletionRequest.user))
        .order_by(DeletionRequest.created_at, DeletionRequest.id)
    )
    page = paginate(db, query, limit, offset)
    page["items"] = [
        {
            "id": item.id,
            "created_at": item.created_at,
            "user": item.user,
            "future_visits": db.scalar(select(func.count(Appointment.id)).where(*_future_visits(item.user_id))),
        }
        for item in page["items"]
    ]
    return page


def anonymize(db: Session, actor: User, request_id: int, confirm_email: str) -> User:
    """Незворотно стирає особисті дані власника. Лише за його запитом і з повторно введеним email."""
    request = db.scalar(select(DeletionRequest).where(DeletionRequest.id == request_id).with_for_update())
    if request is None:
        raise NotFoundError("Запит не знайдено")
    if request.resolved_at is not None:
        raise ConflictError("Запит уже виконано")
    user = db.get(User, request.user_id)
    _check_owner(user)
    if confirm_email.strip().lower() != user.email:
        raise InvalidDataError("Email не збігається з акаунтом")
    now = scheduling.now()
    _close_access(db, user)
    user.full_name = f"Видалений користувач #{user.id}"
    user.email = f"deleted-{user.id}@invalid.local"
    user.phone = None
    user.notify_email = False
    user.notify_telegram = False
    user.hashed_password = hash_password(secrets.token_urlsafe(32))
    user.anonymized_at = now
    # у тексті помилки доставки може бути адреса власника
    db.execute(update(Reminder).where(Reminder.user_id == user.id, Reminder.error.is_not(None)).values(error=None))
    request.resolved_at = now
    request.resolved_by_id = actor.id
    db.flush()
    db.refresh(user)
    return user
