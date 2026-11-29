"""Domain-specific exceptions and FastAPI exception handlers."""

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse


class CrossSignalError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ValidationFailedError(CrossSignalError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)


class ResourceNotFoundError(CrossSignalError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=status.HTTP_404_NOT_FOUND)


class RateLimitExceededError(CrossSignalError):
    def __init__(self, message: str = "Rate limit exceeded. Please retry shortly.") -> None:
        super().__init__(message, status_code=status.HTTP_429_TOO_MANY_REQUESTS)


async def crosssignal_exception_handler(_request: Request, exc: CrossSignalError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


def raise_not_found(entity_name: str, identifier: object) -> None:
    raise HTTPException(status_code=404, detail=f"{entity_name} '{identifier}' not found")
