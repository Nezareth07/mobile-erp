class AppException(Exception):
    pass


class NotFoundException(AppException):
    pass


class ConflictException(AppException):
    pass


class BadRequestException(AppException):
    pass


class UnauthorizedException(AppException):
    pass


class ForbiddenException(AppException):
    pass


class ServiceUnavailableException(AppException):
    """Un recurso externo (p. ej. la impresora de comprobantes) no esta
    disponible en este momento."""

    pass