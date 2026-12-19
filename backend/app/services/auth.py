from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.models import User
from app.services import users


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = users.get_by_email(db, email)
    if user is None or not user.is_active or not verify_password(password, user.hashed_password):
        return None
    return user
