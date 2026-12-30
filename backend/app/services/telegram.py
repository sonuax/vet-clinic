"""Telegram-бот: надсилання, підключення власника за одноразовим кодом і polling.

Токен бота береться з .env. Без нього канал вимкнено, сервер усе одно працює.
Повідомлення про помилки не містять токена: він є в адресі запиту до Telegram.
"""

import hashlib
import logging
import secrets
import threading
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import User, UserRole
from app.services import scheduling
from app.services.errors import UnavailableError

log = logging.getLogger("vetclinic.telegram")

_username: str | None = None


class TelegramError(Exception):
    """Помилка Telegram; retry=False, якщо повторна спроба не допоможе."""

    def __init__(self, message: str, retry: bool = True):
        super().__init__(message)
        self.retry = retry


def enabled() -> bool:
    return bool(get_settings().telegram_bot_token)


def api(method: str, *, http_timeout: float = 10, **params: Any) -> Any:
    """Виклик Bot API; повертає поле result. `timeout` у params — long polling самого Telegram."""
    token = get_settings().telegram_bot_token
    if not token:
        raise TelegramError("Telegram вимкнено: не задано TELEGRAM_BOT_TOKEN", retry=False)
    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{token}/{method}", json=params, timeout=http_timeout
        )
    except httpx.HTTPError as error:
        # str(error) може містити адресу з токеном
        raise TelegramError(f"Telegram недоступний ({type(error).__name__})") from None
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code != 200 or not body.get("ok"):
        description = body.get("description") or f"HTTP {response.status_code}"
        # 4xx (бот заблоковано, чат не існує, неправильний токен): повтор нічого не змінить
        raise TelegramError(f"Telegram: {description}", retry=response.status_code >= 500 or response.status_code == 429)
    return body["result"]


Button = tuple[str, str]  # (текст, callback_data або https-адреса)
# один рядок кнопок або кілька рядків (список рядків)
Buttons = list[Button] | list[list[Button]]

DONE, SKIP = "d", "s"


def procedure_buttons(procedure_id: int, moment: str | None = None) -> list[Button]:
    """«✓ Виконано» / «Пропущено»; `moment` («28.12 08:00») — коли в повідомленні кілька доз."""
    done = f"✓ {moment}" if moment else "✓ Виконано"
    return [(done, f"p:{procedure_id}:{DONE}"), ("Пропущено", f"p:{procedure_id}:{SKIP}")]


def _keyboard(buttons: Buttons) -> list[list[dict[str, str]]]:
    rows = buttons if isinstance(buttons[0], list) else [buttons]
    return [
        [{"text": label, "url" if data.startswith("https://") else "callback_data": data} for label, data in row]
        for row in rows
    ]


def without_procedure(markup: dict[str, Any] | None, procedure_id: str) -> list[list[dict[str, Any]]]:
    """Клавіатура повідомлення без рядка відміченої дози: інші дози ще можна відмітити."""
    rows = (markup or {}).get("inline_keyboard") or []
    return [
        row
        for row in rows
        if not any((button.get("callback_data") or "").split(":")[1:2] == [procedure_id] for button in row)
    ]


def is_public_url(url: str) -> bool:
    """Адреса, яку Telegram прийме в кнопці: https і не цей комп'ютер."""
    parts = urlsplit(url)
    return parts.scheme == "https" and "." in (parts.hostname or "") and parts.hostname != "127.0.0.1"


def send_message(chat_id: str, text: str, buttons: Buttons | None = None) -> None:
    params: dict[str, Any] = {"chat_id": chat_id, "text": text}
    if buttons:
        params["reply_markup"] = {"inline_keyboard": _keyboard(buttons)}
    api("sendMessage", **params)


def bot_username() -> str | None:
    global _username
    settings = get_settings()
    if settings.telegram_bot_username:
        return settings.telegram_bot_username.lstrip("@")
    if _username is None and enabled():
        try:
            _username = api("getMe")["username"]
        except TelegramError as error:
            log.warning("Не вдалося отримати ім'я бота: %s", error)
    return _username


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def create_link(db: Session, user: User) -> dict[str, Any]:
    """Новий одноразовий код; попередній стає недійсним."""
    if not enabled():
        raise UnavailableError("Telegram не налаштовано на сервері")
    username = bot_username()
    if username is None:
        raise UnavailableError("Telegram-бот зараз недоступний, спробуйте пізніше")
    code = secrets.token_urlsafe(16)
    expires_at = scheduling.now() + timedelta(minutes=get_settings().telegram_link_minutes)
    user.telegram_link_hash = _hash(code)
    user.telegram_link_expires_at = expires_at
    db.flush()
    return {"url": f"https://t.me/{username}?start={code}", "expires_at": expires_at}


def disconnect(db: Session, user: User) -> None:
    user.telegram_chat_id = None
    user.telegram_username = None
    user.telegram_link_hash = None
    user.telegram_link_expires_at = None
    db.flush()


def connect(db: Session, code: str, chat_id: str, username: str | None) -> str:
    """Прив'язує чат до власника за кодом. Повертає текст відповіді боту."""
    user = db.scalar(select(User).where(User.telegram_link_hash == _hash(code)).with_for_update())
    expires = user.telegram_link_expires_at if user else None
    if user is None or expires is None or expires < scheduling.now():
        return "Код недійсний або застарів. Натисніть «Підключити Telegram» у профілі ще раз."
    if user.role != UserRole.OWNER or not user.is_active:
        return "Цей обліковий запис не може отримувати нагадування."
    taken = db.scalar(select(User).where(User.telegram_chat_id == chat_id, User.id != user.id))
    if taken is not None:
        return "Цей Telegram уже підключено до іншого облікового запису. Відключіть його там."
    user.telegram_chat_id = chat_id
    user.telegram_username = username
    user.telegram_link_hash = None
    user.telegram_link_expires_at = None
    db.flush()
    # нагадування для вже запланованих прийомів і процедур
    from app.services import reminders

    reminders.sync_owner(db, user)
    return "Готово! Нагадування про прийоми й лікування надходитимуть сюди. Відключити: /stop"


def handle_update(db: Session, update: dict[str, Any]) -> str | None:
    """Обробляє одне оновлення; повертає (і надсилає) відповідь, якщо вона потрібна."""
    message = update.get("message") or {}
    text = (message.get("text") or "").strip()
    chat = message.get("chat") or {}
    if chat.get("type") != "private" or not text.startswith("/"):
        return None
    chat_id = str(chat["id"])
    command, _, argument = text.partition(" ")
    command = command.split("@")[0]
    if command == "/start" and argument.strip():
        reply = connect(db, argument.strip(), chat_id, (message.get("from") or {}).get("username"))
    elif command == "/stop":
        user = db.scalar(select(User).where(User.telegram_chat_id == chat_id))
        if user is not None:
            disconnect(db, user)
            reply = "Telegram відключено, нагадування сюди більше не надходитимуть."
        else:
            reply = "Цей Telegram ще не підключено."
    elif command == "/start":
        reply = "Щоб підключити нагадування, натисніть «Підключити Telegram» у профілі на сайті."
    else:
        return None
    db.commit()
    return reply


def handle_callback(db: Session, callback: dict[str, Any]) -> str:
    """Кнопки «✓ Виконано» / «Пропущено»: ставить статус процедури від імені власника чату.

    Права ті самі, що й на сайті: лише процедури «вдома» власних тварин.
    """
    from app.models import ProcedureStatus
    from app.services import reminders, treatment_schedule
    from app.services.errors import ServiceError

    chat_id = str((((callback.get("message") or {}).get("chat")) or {}).get("id", ""))
    parts = (callback.get("data") or "").split(":")
    if len(parts) != 3 or parts[0] != "p" or not parts[1].isdigit() or parts[2] not in (DONE, SKIP):
        return "Невідома дія."
    user = db.scalar(select(User).where(User.telegram_chat_id == chat_id)) if chat_id else None
    if user is None or user.role != UserRole.OWNER or not user.is_active:
        return "Цей Telegram не підключено до облікового запису."
    status = ProcedureStatus.DONE if parts[2] == DONE else ProcedureStatus.SKIPPED
    try:
        procedure = treatment_schedule.mark(db, user, int(parts[1]), status, None)
    except ServiceError as error:
        db.rollback()
        return str(error)
    db.commit()
    reminders.send_notices(db, plan_id=procedure.plan_id)
    return "Записано: виконано ✓" if status == ProcedureStatus.DONE else "Записано: пропущено"


def process_updates(updates: list[dict[str, Any]]) -> None:
    for update in updates:
        callback = update.get("callback_query")
        if callback:
            with SessionLocal() as db:
                try:
                    answer = handle_callback(db, callback)
                except Exception:
                    log.exception("Помилка обробки кнопки Telegram")
                    db.rollback()
                    answer = "Не вдалося записати, спробуйте на сайті."
            try:
                api("answerCallbackQuery", callback_query_id=callback.get("id"), text=answer)
                message = callback.get("message") or {}
                if answer.startswith("Записано") and message.get("message_id"):
                    # відмічену процедуру вдруге з Telegram не змінити: її кнопки прибираємо, решту лишаємо
                    procedure_id = (callback.get("data") or "").split(":")[1]
                    api(
                        "editMessageReplyMarkup",
                        chat_id=message["chat"]["id"],
                        message_id=message["message_id"],
                        reply_markup={"inline_keyboard": without_procedure(message.get("reply_markup"), procedure_id)},
                    )
            except TelegramError as error:
                log.warning("Не вдалося відповісти на кнопку Telegram: %s", error)
            continue
        with SessionLocal() as db:
            try:
                reply = handle_update(db, update)
            except Exception:
                log.exception("Помилка обробки оновлення Telegram")
                db.rollback()
                continue
            chat_id = ((update.get("message") or {}).get("chat") or {}).get("id")
        if reply and chat_id is not None:
            try:
                send_message(str(chat_id), reply)
            except TelegramError as error:
                log.warning("Не вдалося відповісти в Telegram: %s", error)


class Poller(threading.Thread):
    """Long polling getUpdates у фоновому потоці."""

    def __init__(self):
        super().__init__(name="telegram-poller", daemon=True)
        self.stopping = threading.Event()

    def run(self) -> None:
        offset = None
        log.info("Telegram polling запущено")
        while not self.stopping.is_set():
            try:
                params: dict[str, Any] = {"timeout": 20, "allowed_updates": ["message", "callback_query"]}
                if offset is not None:
                    params["offset"] = offset
                updates = api("getUpdates", http_timeout=30, **params)
                for update in updates:
                    offset = update["update_id"] + 1
                process_updates(updates)
            except TelegramError as error:
                log.warning("Telegram polling: %s", error)
                self.stopping.wait(10 if error.retry else 60)
            except Exception:
                log.exception("Telegram polling: несподівана помилка")
                self.stopping.wait(10)

    def stop(self) -> None:
        self.stopping.set()
