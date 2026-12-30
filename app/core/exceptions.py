class AppError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class AuthenticationError(AppError):
    """Invalid credentials or expired/malformed token."""


class AuthorizationError(AppError):
    """Authenticated user lacks tenant/team permissions"""


class ConflictError(AppError):
    """Resource already exists"""


class NotFoundError(AppError):
    """Requested entity does not exist or is outside tenant scope"""
