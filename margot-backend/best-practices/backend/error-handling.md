---
title: Error Handling
category: error_handling
language: python
framework: fastapi
confidence: 1.0
---

# Error Handling

## Overview

Proper error handling in FastAPI ensures consistent, informative responses when things go wrong. This includes validation errors, business logic errors, and unexpected exceptions.

## Benefits

- **Consistency**: Uniform error response format
- **Debugging**: Clear error messages for development
- **Security**: Hide sensitive details in production
- **User Experience**: Actionable error messages

## Code Examples

### Custom Exception Classes

```python
from fastapi import HTTPException, status

class AppException(Exception):
    """Base exception for application errors."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "APP_ERROR",
        details: dict | None = None,
    ):
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}
        super().__init__(message)

class NotFoundError(AppException):
    """Resource not found."""

    def __init__(self, resource: str, identifier: str):
        super().__init__(
            message=f"{resource} with id '{identifier}' not found",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
            details={"resource": resource, "id": identifier},
        )

class ValidationError(AppException):
    """Business validation failed."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            details={"field": field} if field else {},
        )

class AuthenticationError(AppException):
    """Authentication failed."""

    def __init__(self, message: str = "Authentication required"):
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="AUTH_ERROR",
        )
```

### Global Exception Handler

```python
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import logging

logger = logging.getLogger(__name__)

app = FastAPI()

@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException):
    """Handle custom application exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            }
        },
    )

@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    # Log the full exception for debugging
    logger.exception(f"Unexpected error: {exc}")

    # Return generic error (hide details in production)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {},
            }
        },
    )
```

### Error Response Model

```python
from pydantic import BaseModel
from typing import Any

class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}

class ErrorResponse(BaseModel):
    error: ErrorDetail

# Document error responses in endpoints
@app.get(
    "/users/{user_id}",
    responses={
        404: {"model": ErrorResponse, "description": "User not found"},
        401: {"model": ErrorResponse, "description": "Authentication required"},
    },
)
async def get_user(user_id: str):
    user = await db.get(User, user_id)
    if not user:
        raise NotFoundError("User", user_id)
    return user
```

### Context Manager for Error Handling

```python
from contextlib import asynccontextmanager
from sqlalchemy.exc import IntegrityError

@asynccontextmanager
async def handle_db_errors():
    """Context manager for database error handling."""
    try:
        yield
    except IntegrityError as e:
        if "unique constraint" in str(e).lower():
            raise ValidationError("A record with this value already exists")
        if "foreign key" in str(e).lower():
            raise ValidationError("Referenced record does not exist")
        raise AppException("Database constraint violation")

# Usage
async def create_user(data: UserCreate):
    async with handle_db_errors():
        user = User(**data.model_dump())
        db.add(user)
        await db.commit()
        return user
```

### Result Pattern (Alternative to Exceptions)

```python
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")

@dataclass
class Success(Generic[T]):
    value: T

@dataclass
class Failure:
    error: str
    code: str = "ERROR"

Result = Success[T] | Failure

# Service method returning Result
async def get_user_result(user_id: str) -> Result[User]:
    user = await db.get(User, user_id)
    if not user:
        return Failure("User not found", "NOT_FOUND")
    return Success(user)

# Endpoint handling Result
@app.get("/users/{user_id}")
async def get_user(user_id: str):
    result = await get_user_result(user_id)

    match result:
        case Success(user):
            return user
        case Failure(error, code):
            raise HTTPException(
                status_code=404 if code == "NOT_FOUND" else 400,
                detail=error,
            )
```

### Logging and Monitoring

```python
import logging
from fastapi import Request
import time

logger = logging.getLogger(__name__)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests and errors."""
    start_time = time.time()
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))

    try:
        response = await call_next(request)
        duration = time.time() - start_time

        logger.info(
            f"{request.method} {request.url.path} "
            f"status={response.status_code} "
            f"duration={duration:.3f}s "
            f"request_id={request_id}"
        )

        return response

    except Exception as e:
        duration = time.time() - start_time
        logger.error(
            f"{request.method} {request.url.path} "
            f"error={type(e).__name__} "
            f"duration={duration:.3f}s "
            f"request_id={request_id}",
            exc_info=True,
        )
        raise
```

## When to Use

- **Business rules**: Validation, authorization failures
- **Resource access**: Not found, forbidden
- **External services**: Timeouts, connection errors
- **Data integrity**: Constraint violations

## Common Pitfalls

- **Exposing internals**: Don't leak stack traces in production
- **Inconsistent format**: Use same structure everywhere
- **Missing logging**: Always log exceptions server-side
- **Generic messages**: Provide actionable error details

## Related Patterns

- **Pydantic Validation**: Automatic request validation
- **Custom Validators**: Complex validation logic
- **Middleware**: Cross-cutting error handling
