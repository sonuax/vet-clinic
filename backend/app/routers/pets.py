from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile

from app.core.deps import CurrentUser, DbSession, PageParams, PathId, QueryId, Search, require_roles
from app.models import User, UserRole
from app.schemas.common import Page
from app.schemas.pet import PetCreate, PetRead, PetUpdate
from app.services import pets, photos

router = APIRouter(prefix="/pets", tags=["pets"])

PetRemover = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.OWNER))]


@router.get("", response_model=Page[PetRead])
def list_pets(
    db: DbSession,
    actor: CurrentUser,
    page: PageParams,
    owner_id: QueryId = None,
    species: Search = None,
    search: Search = None,
):
    return pets.list_pets(
        db,
        actor,
        owner_id=owner_id,
        species=species,
        search=search,
        limit=page.limit,
        offset=page.offset,
    )


@router.post("", response_model=PetRead, status_code=201)
def create_pet(data: PetCreate, db: DbSession, actor: CurrentUser):
    pet = pets.create_pet(db, actor, data)
    db.commit()
    return pet


@router.get("/{pet_id}", response_model=PetRead)
def get_pet(pet_id: PathId, db: DbSession, actor: CurrentUser):
    return pets.get_pet(db, actor, pet_id)


@router.patch("/{pet_id}", response_model=PetRead)
def update_pet(pet_id: PathId, data: PetUpdate, db: DbSession, actor: CurrentUser):
    pet = pets.update_pet(db, actor, pet_id, data)
    db.commit()
    return pet


@router.post("/{pet_id}/photo", response_model=PetRead)
def upload_photo(pet_id: PathId, file: UploadFile, db: DbSession, actor: CurrentUser):
    content = file.file.read(photos.MAX_PHOTO_BYTES + 1)
    pet, previous = pets.set_photo(db, actor, pet_id, content)
    db.commit()
    photos.delete(previous)
    return pet


@router.delete("/{pet_id}/photo", response_model=PetRead)
def remove_photo(pet_id: PathId, db: DbSession, actor: CurrentUser):
    pet, previous = pets.remove_photo(db, actor, pet_id)
    db.commit()
    photos.delete(previous)
    return pet


@router.delete("/{pet_id}", status_code=204)
def delete_pet(pet_id: PathId, db: DbSession, actor: PetRemover) -> None:
    photo = pets.delete_pet(db, actor, pet_id)
    db.commit()
    photos.delete(photo)
