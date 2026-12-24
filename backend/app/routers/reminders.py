"""Нагадування: власник бачить свої, лікар — своїх пацієнтів (лише перегляд)."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import ClinicalUser, CurrentUser, DbSession, PageParams, PathId, QueryId, require_roles
from app.models import ReminderChannel, ReminderStatus, UserRole
from app.schemas.common import Page
from app.schemas.reminder import ChannelAvailability, ReminderRead, SendTestResult, UnreadCount
from app.services import delivery, reminders

router = APIRouter(prefix="/reminders", tags=["reminders"])

OwnerUser = Annotated[object, Depends(require_roles(UserRole.OWNER))]


@router.get("", response_model=Page[ReminderRead])
def list_reminders(
    db: DbSession,
    actor: ClinicalUser,  # тексти нагадувань містять лікування, тож адміністратору — лише лічильник на дашборді
    page: PageParams,
    status: Annotated[list[ReminderStatus] | None, Query()] = None,
    channel: ReminderChannel | None = None,
    pet_id: QueryId = None,
    appointment_id: QueryId = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    newest_first: bool = False,
):
    return reminders.list_reminders(
        db,
        actor,
        statuses=status,
        channel=channel,
        pet_id=pet_id,
        appointment_id=appointment_id,
        date_from=date_from,
        date_to=date_to,
        newest_first=newest_first,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/channels", response_model=ChannelAvailability)
def channels(actor: CurrentUser):
    return {"email": delivery.email_enabled(), "telegram": delivery.telegram_enabled()}


@router.post("/test", response_model=SendTestResult)
def send_test(actor: OwnerUser):
    """Тестове нагадування в усі ввімкнені канали; результат по кожному каналу."""
    return reminders.send_test(actor)


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(db: DbSession, actor: CurrentUser):
    return {"count": reminders.unread_count(db, actor)}


@router.post("/read-all", response_model=UnreadCount)
def read_all(db: DbSession, actor: OwnerUser):
    count = reminders.mark_all_read(db, actor)
    db.commit()
    return {"count": count}


@router.post("/{reminder_id}/read", response_model=UnreadCount)
def read(reminder_id: PathId, db: DbSession, actor: OwnerUser):
    reminders.mark_read(db, actor, reminder_id)
    db.commit()
    return {"count": reminders.unread_count(db, actor)}
