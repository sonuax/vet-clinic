from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.models import Appointment, MedicalRecord, Pet, TreatmentPlan, User, UserRole
from app.schemas.pet import PetCreate, PetUpdate
from app.services import photos, treatment_schedule
from app.services.common import apply_changes, paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError


def limit_to_owner(query: Select, model, actor: User) -> Select:
    """OWNER бачить лише записи про своїх тварин. model має поле pet_id."""
    if actor.role == UserRole.OWNER:
        query = query.join(Pet, model.pet_id == Pet.id).where(Pet.owner_id == actor.id)
    return query


def get_pet(db: Session, actor: User, pet_id: int) -> Pet:
    pet = db.get(Pet, pet_id)
    # чужа тварина для власника виглядає як неіснуюча, щоб не розкривати id
    if pet is None or (actor.role == UserRole.OWNER and pet.owner_id != actor.id):
        raise NotFoundError("Тварину не знайдено")
    return pet


def list_pets(
    db: Session,
    actor: User,
    *,
    owner_id: int | None,
    species: str | None,
    search: str | None,
    limit: int,
    offset: int,
):
    query = select(Pet).order_by(Pet.id)
    if actor.role == UserRole.OWNER:
        query = query.where(Pet.owner_id == actor.id)
    if owner_id is not None:
        query = query.where(Pet.owner_id == owner_id)
    if species:
        query = query.where(Pet.species.icontains(species, autoescape=True))
    if search:
        query = query.where(
            or_(
                Pet.name.icontains(search, autoescape=True),
                Pet.microchip.icontains(search, autoescape=True),
            )
        )
    return paginate(db, query, limit, offset)


def _check_microchip(db: Session, microchip: str | None, pet_id: int | None = None) -> None:
    if microchip is None:
        return
    found = db.scalar(select(Pet.id).where(Pet.microchip == microchip))
    if found is not None and found != pet_id:
        raise ConflictError("Тварина з таким мікрочипом уже зареєстрована")


def create_pet(db: Session, actor: User, data: PetCreate) -> Pet:
    owner_id = data.owner_id
    if actor.role == UserRole.OWNER:
        if owner_id not in (None, actor.id):
            raise ForbiddenError("Власник може додавати лише своїх тварин")
        owner_id = actor.id
    else:
        owner = db.get(User, owner_id) if owner_id else None
        if owner is None or owner.role != UserRole.OWNER or not owner.is_active:
            raise InvalidDataError("owner_id має вказувати на активного власника")
    _check_microchip(db, data.microchip)
    pet = Pet(**data.model_dump(exclude={"owner_id"}), owner_id=owner_id)
    db.add(pet)
    db.flush()
    return pet


def update_pet(db: Session, actor: User, pet_id: int, data: PetUpdate) -> Pet:
    pet = get_pet(db, actor, pet_id)
    _check_microchip(db, data.microchip, pet.id)
    previous_weight = pet.weight_kg
    apply_changes(pet, data)
    db.flush()
    if pet.weight_kg != previous_weight:
        treatment_schedule.recalculate_doses(db, pet)
    return pet


def set_photo(db: Session, actor: User, pet_id: int, content: bytes) -> tuple[Pet, str | None]:
    """Повертає тварину та ім'я попереднього файлу: його видаляють після commit."""
    pet = get_pet(db, actor, pet_id)
    previous = pet.photo
    pet.photo = photos.save(content)
    db.flush()
    return pet, previous


def delete_pet(db: Session, actor: User, pet_id: int) -> str | None:
    """Повертає ім'я файлу фото: його видаляють після commit."""
    pet = get_pet(db, actor, pet_id)
    for model in (Appointment, MedicalRecord, TreatmentPlan):
        if db.scalar(select(model.id).where(model.pet_id == pet.id).limit(1)) is not None:
            raise ConflictError("Тварина має медичну історію або прийоми, видалення неможливе")
    db.delete(pet)
    db.flush()
    return pet.photo
