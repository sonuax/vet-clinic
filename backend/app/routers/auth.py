from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.core.deps import CurrentUser, DbSession, require_roles
from app.core.security import create_access_token
from app.models import User, UserRole
from app.schemas.account import PasswordChange, PasswordConfirm
from app.schemas.auth import Token
from app.schemas.reminder import NotificationSettings, TelegramLink
from app.schemas.user import RegisterRequest, UserRead
from app.services import accounts, auth, reminders, telegram, users

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=201)
def register(data: RegisterRequest, db: DbSession) -> User:
    """Самостійна реєстрація власника тварини."""
    user = users.register_owner(db, data)
    db.commit()
    return user


@router.post("/login", response_model=Token)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession) -> Token:
    # поле username у формі OAuth2 містить email
    user = auth.authenticate(db, form.username, form.password)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Неправильний email або пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token(user.id, user.token_version))


@router.get("/me", response_model=UserRead)
def me(user: CurrentUser) -> User:
    return user


@router.post("/me/password", response_model=Token)
def change_password(data: PasswordChange, db: DbSession, user: CurrentUser) -> Token:
    """Зміна пароля (усі ролі): інші сесії завершено, у відповіді новий токен для цієї."""
    accounts.change_password(db, user, data.current_password, data.new_password)
    db.commit()
    return Token(access_token=create_access_token(user.id, user.token_version))


OwnerUser = Annotated[User, Depends(require_roles(UserRole.OWNER))]


@router.patch("/me", response_model=UserRead)
def update_notifications(data: NotificationSettings, db: DbSession, user: OwnerUser) -> User:
    """Власник вибирає, куди надсилати нагадування (на сайті — завжди)."""
    for name, value in data.model_dump(exclude_unset=True).items():
        if value is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Поле {name} не може бути null")
        setattr(user, name, value)
    db.flush()
    reminders.sync_owner(db, user)
    db.commit()
    return user


@router.post("/me/telegram/link", response_model=TelegramLink)
def telegram_link(db: DbSession, user: OwnerUser):
    """Посилання на бота з одноразовим кодом: t.me/<бот>?start=<код>."""
    link = telegram.create_link(db, user)
    db.commit()
    return link


@router.delete("/me/telegram", response_model=UserRead)
def telegram_disconnect(db: DbSession, user: OwnerUser) -> User:
    telegram.disconnect(db, user)
    reminders.sync_owner(db, user)
    db.commit()
    return user


@router.post("/me/deactivate", status_code=204)
def deactivate(data: PasswordConfirm, db: DbSession, user: OwnerUser) -> None:
    """Власник закриває свій акаунт: майбутні прийоми скасовано, усі сесії завершено. Відновлює адміністратор."""
    accounts.deactivate(db, user, data.password)
    db.commit()


@router.post("/me/deletion-request", response_model=UserRead, status_code=201)
def request_deletion(data: PasswordConfirm, db: DbSession, user: OwnerUser) -> User:
    """Запит на видалення особистих даних; виконує адміністратор."""
    accounts.request_deletion(db, user, data.password)
    db.commit()
    return user


@router.delete("/me/deletion-request", response_model=UserRead)
def withdraw_deletion(db: DbSession, user: OwnerUser) -> User:
    accounts.withdraw_request(db, user)
    db.commit()
    return user
