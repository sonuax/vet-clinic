from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.routers import (
    appointments,
    auth,
    clinic_schedule,
    deletion_requests,
    drugs,
    hospital_stays,
    medical_records,
    patients,
    pets,
    reminders,
    reports,
    services,
    templates,
    treatment_plans,
    treatment_procedures,
    users,
)
from app.services import scheduler
from app.services.errors import (
    ConflictError,
    ForbiddenError,
    InvalidDataError,
    NotFoundError,
    RateLimitError,
    ServiceError,
    UnavailableError,
)



@asynccontextmanager
async def lifespan(app: FastAPI):
    # планувальник нагадувань і Telegram-бот; у тестах вимкнено (SCHEDULER_ENABLED=false)
    scheduler.start()
    try:
        yield
    finally:
        scheduler.stop()


app = FastAPI(title="Vet Clinic API", lifespan=lifespan)

ERROR_STATUS = {
    NotFoundError: 404,
    ForbiddenError: 403,
    ConflictError: 409,
    InvalidDataError: 422,
    RateLimitError: 429,
    UnavailableError: 503,
}


@app.exception_handler(ServiceError)
def handle_service_error(request: Request, error: ServiceError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=ERROR_STATUS[type(error)])


@app.exception_handler(IntegrityError)
def handle_integrity_error(request: Request, error: IntegrityError) -> JSONResponse:
    # запобіжник на випадок одночасних запитів, які обійшли перевірки в сервісах
    return JSONResponse({"detail": "Конфлікт даних"}, status_code=409)


api = APIRouter(prefix="/api")
for module in (
    auth,
    users,
    pets,
    services,
    appointments,
    clinic_schedule,
    deletion_requests,
    medical_records,
    patients,
    treatment_plans,
    treatment_procedures,
    reminders,
    reports,
    drugs,
    templates,
    hospital_stays,
):
    api.include_router(module.router)


@api.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(api)

# фото тварин; теки ще може не бути, вона з'являється з першим завантаженням
app.mount("/media", StaticFiles(directory=get_settings().media_dir, check_dir=False), name="media")
