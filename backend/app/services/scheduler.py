"""Фоновий планувальник: щохвилини надсилає нагадування, що настали; раз на 15 хв перевіряє невідмічені дози;
слухає Telegram-бота."""

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services import delivery, reminders, telegram, unmarked_alerts

log = logging.getLogger("vetclinic.scheduler")

_scheduler: BackgroundScheduler | None = None
_poller: telegram.Poller | None = None


def run_once() -> int:
    with SessionLocal() as db:
        return reminders.process_due(db)


def _tick() -> None:
    try:
        sent = run_once()
        if sent:
            log.info("Оброблено нагадувань: %s", sent)
    except Exception:
        log.exception("Помилка під час надсилання нагадувань")


def check_unmarked() -> int:
    with SessionLocal() as db:
        return unmarked_alerts.run(db)


def _unmarked_tick() -> None:
    try:
        sent = check_unmarked()
        if sent:
            log.info("Сповіщень про невідмічені дози: %s", sent)
    except Exception:
        log.exception("Помилка під час перевірки невідмічених доз")


def start() -> None:
    global _scheduler, _poller
    settings = get_settings()
    if not settings.scheduler_enabled:
        log.info("Планувальник нагадувань вимкнено (SCHEDULER_ENABLED=false)")
        return
    delivery.log_disabled_channels()
    _scheduler = BackgroundScheduler(timezone="UTC")
    # один екземпляр завдання: затримана хвилина не накопичується
    _scheduler.add_job(
        _tick,
        "interval",
        seconds=settings.reminder_check_seconds,
        max_instances=1,
        coalesce=True,
        id="send-reminders",
    )
    _scheduler.add_job(
        _unmarked_tick,
        "interval",
        minutes=unmarked_alerts.CHECK_MINUTES,
        max_instances=1,
        coalesce=True,
        id="unmarked-doses",
    )
    _scheduler.start()
    if telegram.enabled():
        _poller = telegram.Poller()
        _poller.start()


def stop() -> None:
    global _scheduler, _poller
    if _poller is not None:
        _poller.stop()
        _poller = None
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
