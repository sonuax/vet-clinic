from fastapi import APIRouter, FastAPI

from app.routers import (
    appointments,
    auth,
    medical_records,
    pets,
    reminders,
    reports,
    treatment_plans,
    users,
)

app = FastAPI(title="Vet Clinic API")

api = APIRouter(prefix="/api")
for module in (
    auth,
    users,
    pets,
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
