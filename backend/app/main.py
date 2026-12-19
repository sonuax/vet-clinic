from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.routers import (
    appointments,
    auth,
    medical_records,
    pets,
    reminders,
    reports,
    services,
    treatment_plans,
    users,
)
from app.services.errors import (
    ConflictError,
    ForbiddenError,
    InvalidDataError,
    NotFoundError,
    ServiceError,
)

app = FastAPI(title="Vet Clinic API")

ERROR_STATUS = {
    NotFoundError: 404,
    ForbiddenError: 403,
    ConflictError: 409,
    InvalidDataError: 422,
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
    medical_records,
    treatment_plans,
    reminders,
    reports,
):
    api.include_router(module.router)


@api.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(api)
