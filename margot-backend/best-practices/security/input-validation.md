---
title: Input Validation
category: security
language: python
framework: fastapi
confidence: 1.0
---

# Input Validation

## Overview

Input validation is the first line of defense against injection attacks, data corruption, and security vulnerabilities. FastAPI with Pydantic provides powerful, declarative validation.

## Benefits

- **Security**: Prevent injection attacks
- **Data Integrity**: Ensure valid data enters system
- **User Experience**: Clear error messages
- **Documentation**: Self-documenting API contracts

## Code Examples

### Pydantic Validation

```python
from pydantic import BaseModel, Field, field_validator, EmailStr
from typing import Annotated
import re

class UserCreate(BaseModel):
    email: EmailStr  # Built-in email validation
    username: str = Field(
        min_length=3,
        max_length=50,
        pattern=r'^[a-zA-Z0-9_-]+$',  # Alphanumeric only
    )
    password: str = Field(min_length=8, max_length=128)
    age: int = Field(ge=13, le=120)  # Between 13 and 120

    @field_validator('username')
    @classmethod
    def username_alphanumeric(cls, v: str) -> str:
        if not v.replace('_', '').replace('-', '').isalnum():
            raise ValueError('Username must be alphanumeric')
        return v.lower()  # Normalize to lowercase

    @field_validator('password')
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not re.search(r'[A-Z]', v):
            raise ValueError('Password must contain uppercase letter')
        if not re.search(r'[a-z]', v):
            raise ValueError('Password must contain lowercase letter')
        if not re.search(r'\d', v):
            raise ValueError('Password must contain digit')
        return v
```

### Path and Query Parameter Validation

```python
from fastapi import FastAPI, Path, Query, HTTPException
from uuid import UUID

app = FastAPI()

@app.get("/users/{user_id}")
async def get_user(
    user_id: UUID = Path(..., description="Valid UUID"),
):
    # UUID automatically validated
    return {"user_id": user_id}

@app.get("/search")
async def search(
    q: str = Query(
        ...,
        min_length=1,
        max_length=100,
        description="Search query",
    ),
    page: int = Query(1, ge=1, le=1000),
    limit: int = Query(20, ge=1, le=100),
):
    # Parameters validated before handler runs
    return {"query": q, "page": page, "limit": limit}
```

### Sanitization

```python
import bleach
from html import escape

class CommentCreate(BaseModel):
    content: str = Field(max_length=5000)

    @field_validator('content')
    @classmethod
    def sanitize_content(cls, v: str) -> str:
        # Remove dangerous HTML tags, keep safe ones
        return bleach.clean(
            v,
            tags=['b', 'i', 'u', 'p', 'br', 'a'],
            attributes={'a': ['href']},
            strip=True,
        )

def sanitize_for_display(text: str) -> str:
    """Escape HTML for safe display."""
    return escape(text)

def sanitize_filename(filename: str) -> str:
    """Sanitize filename for safe storage."""
    # Remove path traversal attempts
    filename = filename.replace('..', '').replace('/', '').replace('\\', '')
    # Remove null bytes
    filename = filename.replace('\x00', '')
    # Keep only safe characters
    return re.sub(r'[^a-zA-Z0-9._-]', '_', filename)
```

### SQL Injection Prevention

```python
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

# SAFE: Using SQLAlchemy ORM (parameterized)
async def get_user_safe(db: AsyncSession, email: str):
    result = await db.execute(
        select(User).where(User.email == email)  # Parameterized
    )
    return result.scalar_one_or_none()

# SAFE: Using text with parameters
async def search_users_safe(db: AsyncSession, query: str):
    result = await db.execute(
        text("SELECT * FROM users WHERE name LIKE :query"),
        {"query": f"%{query}%"}  # Parameterized
    )
    return result.fetchall()

# DANGEROUS: String concatenation (NEVER DO THIS)
async def get_user_unsafe(db: AsyncSession, email: str):
    # SQL INJECTION VULNERABILITY!
    result = await db.execute(
        text(f"SELECT * FROM users WHERE email = '{email}'")
    )
    return result.fetchall()
```

### File Upload Validation

```python
from fastapi import UploadFile, HTTPException
import magic  # python-magic library

ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.pdf'}
ALLOWED_MIMETYPES = {
    'image/jpeg', 'image/png', 'image/gif', 'application/pdf'
}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

async def validate_upload(file: UploadFile) -> bytes:
    """Validate uploaded file."""
    # Check extension
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"File type {ext} not allowed")

    # Read file content
    content = await file.read()

    # Check size
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(400, "File too large (max 10MB)")

    # Verify actual content type (not just extension)
    mime_type = magic.from_buffer(content, mime=True)
    if mime_type not in ALLOWED_MIMETYPES:
        raise HTTPException(400, f"Invalid file content type: {mime_type}")

    await file.seek(0)  # Reset for later use
    return content
```

### URL and Redirect Validation

```python
from urllib.parse import urlparse

ALLOWED_REDIRECT_HOSTS = {'example.com', 'app.example.com'}

def validate_redirect_url(url: str) -> bool:
    """Prevent open redirect vulnerabilities."""
    try:
        parsed = urlparse(url)

        # Only allow relative URLs or whitelisted hosts
        if not parsed.netloc:
            # Relative URL - check for protocol-relative URLs
            if url.startswith('//'):
                return False
            return True

        return parsed.netloc in ALLOWED_REDIRECT_HOSTS
    except Exception:
        return False

@app.get("/redirect")
async def safe_redirect(url: str = Query(...)):
    if not validate_redirect_url(url):
        raise HTTPException(400, "Invalid redirect URL")
    return RedirectResponse(url)
```

### Request Rate and Size Limits

```python
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_size: int = 1024 * 1024):  # 1MB default
        super().__init__(app)
        self.max_size = max_size

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get('content-length')
        if content_length and int(content_length) > self.max_size:
            raise HTTPException(413, "Request too large")
        return await call_next(request)

# Usage
app.add_middleware(RequestSizeLimitMiddleware, max_size=5 * 1024 * 1024)
```

## When to Use

- **All user input**: Forms, queries, headers
- **File uploads**: Validate type, size, content
- **API parameters**: Path, query, body
- **Database queries**: Always parameterize

## Common Pitfalls

- **Client-side only**: Always validate server-side
- **Blacklisting**: Whitelist allowed values instead
- **Trust headers**: Validate Content-Type, Content-Length
- **Missing encoding**: Handle unicode/encoding attacks

## Related Patterns

- **OWASP Guidelines**: Security standards
- **Pydantic**: Declarative validation
- **Rate Limiting**: Prevent abuse
