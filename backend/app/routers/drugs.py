from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.deps import AdminUser, DbSession, PathId, QueryId, Search, require_roles
from app.models import User, UserRole
from app.schemas.drug import AllergenMatch, DrugCreate, DrugRead, DrugUpdate
from app.services import drugs, pets
from app.services.errors import ForbiddenError

router = APIRouter(prefix="/drugs", tags=["drugs"])

# довідник бачать і поповнюють лікар та адміністратор; власник — ні
StaffUser = Annotated[User, Depends(require_roles(UserRole.VET, UserRole.ADMIN))]


@router.get("", response_model=list[DrugRead])
def search_drugs(
    db: DbSession,
    actor: StaffUser,
    query: Search = None,
    pet_id: QueryId = None,
    include_inactive: bool = False,
):
    """До 20 активних препаратів за назвою чи діючою речовиною.

    `pet_id` — зі збігами складу з алергіями тварини; `include_inactive` — уся таблиця (адміністратор).
    """
    if include_inactive and actor.role != UserRole.ADMIN:
        raise ForbiddenError("Деактивовані препарати бачить лише адміністратор")
    pet = pets.get_pet(db, actor, pet_id) if pet_id is not None else None
    found = drugs.search(db, query, include_inactive=include_inactive)
    if pet is None:
        return found
    return [
        DrugRead.model_validate(drug).model_copy(update={"matches": [AllergenMatch(**match) for match in drugs.allergen_matches(pet, drug)]})
        for drug in found
    ]


@router.post("", response_model=DrugRead, status_code=201)
def create_drug(data: DrugCreate, db: DbSession, actor: StaffUser):
    drug = drugs.create_drug(db, actor, data)
    db.commit()
    return drug


@router.patch("/{drug_id}", response_model=DrugRead)
def update_drug(drug_id: PathId, data: DrugUpdate, db: DbSession, actor: AdminUser):
    drug = drugs.update_drug(db, drug_id, data)
    db.commit()
    return drug
