import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.core.deps import AdminUser, DbSession, PageParams, QueryId
from app.models import AppointmentStatus
from app.schemas.common import AppointmentSort, SortOrder
from app.schemas.report import AppointmentPage, Dashboard, ReportSummary
from app.services import reports

router = APIRouter(prefix="/reports", tags=["reports"])

Day = Annotated[dt.date, Query(ge=dt.date(2000, 1, 1), le=dt.date(2100, 12, 31))]
OptionalDay = Annotated[dt.date | None, Query(ge=dt.date(2000, 1, 1), le=dt.date(2100, 12, 31))]


@router.get("/dashboard", response_model=Dashboard)
def dashboard(
    db: DbSession, actor: AdminUser, period: Literal["week", "month", "year"] = "month"
):
    return reports.dashboard(db, period)


@router.get("/summary", response_model=ReportSummary)
def summary(db: DbSession, actor: AdminUser, date_from: Day, date_to: Day):
    return reports.summary(db, date_from, date_to)


@router.get("/summary.csv")
def summary_csv(db: DbSession, actor: AdminUser, date_from: Day, date_to: Day):
    body = reports.to_csv(reports.summary(db, date_from, date_to))
    return Response(
        # BOM, щоб Excel розпізнав кирилицю
        content="\ufeff" + body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="report-{date_from}-{date_to}.csv"'},
    )


@router.get("/appointments", response_model=AppointmentPage)
def appointments(
    db: DbSession,
    actor: AdminUser,
    page: PageParams,
    date_from: OptionalDay = None,
    date_to: OptionalDay = None,
    vet_id: QueryId = None,
    status: AppointmentStatus | None = None,
    sort: AppointmentSort | None = None,
    order: SortOrder = "asc",
):
    return reports.list_appointments(
        db,
        date_from=date_from,
        date_to=date_to,
        vet_id=vet_id,
        status=status,
        limit=page.limit,
        offset=page.offset,
        sort=sort,
        order=order,
    )
