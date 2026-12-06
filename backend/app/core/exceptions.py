"""Domain and HTTP-mappable exceptions."""

from typing import Any


class AppError(Exception):
    """Base application exception."""

    status_code: int = 400
    error_code: str = "APP_ERROR"

    def __init__(self, message: str, *, details: Any = None, status_code: int | None = None, error_code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class UnauthorizedError(AppError):
    status_code = 401
    error_code = "UNAUTHORIZED"


class ForbiddenError(AppError):
    status_code = 403
    error_code = "FORBIDDEN"


class BranchAccessDeniedError(ForbiddenError):
    error_code = "BRANCH_ACCESS_DENIED"


class NotFoundError(AppError):
    status_code = 404
    error_code = "NOT_FOUND"


class ConflictError(AppError):
    status_code = 409
    error_code = "CONFLICT"


class BusinessRuleError(AppError):
    status_code = 422
    error_code = "BUSINESS_RULE_VIOLATION"


class RateLimitExceededError(AppError):
    status_code = 429
    error_code = "RATE_LIMIT_EXCEEDED"
