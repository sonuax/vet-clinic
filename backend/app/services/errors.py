"""Помилки бізнес-логіки. HTTP-коди їм призначає app/main.py."""


class ServiceError(Exception):
    pass


class NotFoundError(ServiceError):
    pass


class ForbiddenError(ServiceError):
    pass


class ConflictError(ServiceError):
    pass


class InvalidDataError(ServiceError):
    pass


class RateLimitError(ServiceError):
    """Занадто часті запити."""


class UnavailableError(ServiceError):
    """Функція тимчасово недоступна: наприклад, канал не налаштовано."""
