"""Відновлення пароля через email: одноразове посилання з токеном.

У базі лише SHA-256 токена (як у коді підключення Telegram). Відповідь на запит завжди однакова,
тож за нею не можна дізнатися, чи є акаунт із такою адресою.
"""

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import User
from app.services import delivery, scheduling, users
from app.services.errors import InvalidDataError

log = logging.getLogger("vetclinic.password_reset")

# повторний лист на той самий акаунт — не частіше
RESEND_SECONDS = 60
INVALID_LINK = "Посилання недійсне: воно застаріло або вже використане. Надішліть лист ще раз"


@dataclass(frozen=True)
class Letter:
    to: str
    subject: str
    body: str


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def clear(user: User) -> None:
    """Скасовує видане посилання (зміна пароля, деактивація, знеособлення)."""
    user.password_reset_hash = None
    user.password_reset_expires_at = None


def request(db: Session, email: str) -> Letter | None:
    """Створює посилання й повертає лист для відправки; None — якщо листа не буде (акаунта немає, закритий, надто часто)."""
    user = db.scalar(select(User).where(User.email == users.normalize_email(email)).with_for_update())
    if user is None or not user.is_active or user.anonymized_at is not None:
        return None
    minutes = get_settings().password_reset_minutes
    now = scheduling.now()
    expires = user.password_reset_expires_at
    # час попереднього запиту = строк дії − тривалість посилання (окремого поля не потрібно)
    if expires is not None and expires - timedelta(minutes=minutes) > now - timedelta(seconds=RESEND_SECONDS):
        return None
    token = secrets.token_urlsafe(32)
    # новий запит замінює хеш, тож попереднє посилання перестає діяти
    user.password_reset_hash = _hash(token)
    user.password_reset_expires_at = now + timedelta(minutes=minutes)
    db.flush()
    link = f"{get_settings().site_url.rstrip('/')}/reset-password#token={token}"
    body = (
        f"Вітаємо, {user.full_name}!\n\n"
        f"Щоб задати новий пароль для VetConnect, відкрийте посилання (діє {minutes} хвилин, лише один раз):\n"
        f"{link}\n\n"
        "Якщо ви не просили відновити пароль, нічого не робіть: пароль лишиться тим самим.\n\n"
        "VetConnect, ветеринарна клініка у Львові"
    )
    return Letter(user.email, "VetConnect: відновлення пароля", body)


def send(letter: Letter) -> None:
    """Фонове завдання після відповіді. Токен і адреса в журнал не потрапляють."""
    if not delivery.email_enabled():
        log.warning("Лист для відновлення пароля не надіслано: не задано SMTP_HOST")
        return
    try:
        delivery.send_email(letter.to, letter.subject, letter.body)
    except delivery.DeliveryError as error:
        log.warning("Лист для відновлення пароля не надіслано: %s", error)


def confirm(db: Session, token: str, new_password: str) -> None:
    """Задає новий пароль за посиланням; посилання одноразове, усі сесії завершуються."""
    user = db.scalar(select(User).where(User.password_reset_hash == _hash(token)).with_for_update())
    expires = user.password_reset_expires_at if user else None
    if user is None or expires is None or expires <= scheduling.now() or not user.is_active or user.anonymized_at is not None:
        raise InvalidDataError(INVALID_LINK)
    user.hashed_password = hash_password(new_password)
    user.token_version += 1
    clear(user)
    db.flush()
