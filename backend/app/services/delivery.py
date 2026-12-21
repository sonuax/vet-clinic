"""Відправлення нагадувань каналами EMAIL і TELEGRAM (IN_APP — лише позначка в базі)."""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings
from app.services import telegram

log = logging.getLogger("vetclinic.delivery")


class DeliveryError(Exception):
    """Помилка відправлення; retry=False, якщо повторна спроба марна."""

    def __init__(self, message: str, retry: bool = True):
        super().__init__(message)
        self.retry = retry


def email_enabled() -> bool:
    return bool(get_settings().smtp_host)


def telegram_enabled() -> bool:
    return telegram.enabled()


def log_disabled_channels() -> None:
    if not email_enabled():
        log.warning("Канал EMAIL вимкнено: не задано SMTP_HOST у .env")
    if not telegram_enabled():
        log.warning("Канал TELEGRAM вимкнено: не задано TELEGRAM_BOT_TOKEN у .env")


def send_email(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not email_enabled():
        raise DeliveryError("Email вимкнено: не задано SMTP_HOST", retry=False)
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except smtplib.SMTPRecipientsRefused as error:
        raise DeliveryError(f"Адресу відхилено: {to}", retry=False) from error
    except (smtplib.SMTPException, OSError) as error:
        raise DeliveryError(f"SMTP: {type(error).__name__}: {error}") from error


def send_telegram(chat_id: str | None, text: str, buttons: telegram.Buttons | None = None) -> None:
    if not telegram_enabled():
        raise DeliveryError("Telegram вимкнено: не задано TELEGRAM_BOT_TOKEN", retry=False)
    if not chat_id:
        raise DeliveryError("Telegram не підключено", retry=False)
    try:
        if buttons:
            telegram.send_message(chat_id, text, buttons=buttons)
        else:
            telegram.send_message(chat_id, text)
    except telegram.TelegramError as error:
        raise DeliveryError(str(error), retry=error.retry) from None
