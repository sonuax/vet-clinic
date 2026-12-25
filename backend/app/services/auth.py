from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.models import User
from app.services import users
from app.services.errors import ForbiddenError


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = users.get_by_email(db, email)
    if user is None or not verify_password(password, user.hashed_password):
        return None
    if not user.is_active:
        # пароль правильний, тож підказка не розкриває чужий акаунт
        if user.deactivated_at is not None:
            raise ForbiddenError("Акаунт деактивовано. Щоб відновити його, зверніться до адміністратора клініки")
        return None
    return user
