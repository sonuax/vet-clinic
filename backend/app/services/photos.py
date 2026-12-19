"""Файли фото тварин у MEDIA_DIR/pets."""

from uuid import uuid4

from app.core.config import get_settings
from app.services.errors import InvalidDataError

MAX_PHOTO_BYTES = 5 * 1024 * 1024


def _extension(content: bytes) -> str | None:
    # тип визначається за вмістом: імені файлу й Content-Type від клієнта не довіряємо
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    return None


def save(content: bytes) -> str:
    if len(content) > MAX_PHOTO_BYTES:
        raise InvalidDataError("Фото завелике: максимум 5 МБ")
    extension = _extension(content)
    if extension is None:
        raise InvalidDataError("Підтримуються лише фото JPEG, PNG або WebP")
    folder = get_settings().media_dir / "pets"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{extension}"
    (folder / name).write_bytes(content)
    return name


def delete(name: str | None) -> None:
    if name:
        (get_settings().media_dir / "pets" / name).unlink(missing_ok=True)
