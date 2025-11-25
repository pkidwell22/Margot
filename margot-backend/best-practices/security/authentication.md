---
title: Authentication Best Practices
category: security
language: python
framework: fastapi
confidence: 1.0
---

# Authentication Best Practices

## Overview

Authentication verifies user identity. Proper implementation protects against unauthorized access, session hijacking, and credential theft. FastAPI integrates well with JWT, OAuth2, and other auth mechanisms.

## Benefits

- **Security**: Protect sensitive resources
- **User Experience**: Seamless login flows
- **Scalability**: Stateless authentication
- **Standards Compliance**: OAuth2, OpenID Connect

## Code Examples

### Password Hashing

```python
from passlib.context import CryptContext

# Use bcrypt with appropriate cost factor
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12,  # Adjust based on server capacity
)

def hash_password(password: str) -> str:
    """Hash password for storage."""
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against hash."""
    return pwd_context.verify(plain_password, hashed_password)

# Usage
hashed = hash_password("user_password")
is_valid = verify_password("user_password", hashed)
```

### JWT Token Management

```python
from datetime import datetime, timedelta
from jose import jwt, JWTError
from pydantic import BaseModel

SECRET_KEY = os.getenv("JWT_SECRET_KEY")  # Use secure random key
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7

class TokenPayload(BaseModel):
    sub: str  # Subject (user ID)
    exp: datetime
    type: str  # "access" or "refresh"

def create_access_token(user_id: str) -> str:
    """Create short-lived access token."""
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "exp": expire,
        "type": "access",
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def create_refresh_token(user_id: str) -> str:
    """Create long-lived refresh token."""
    expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": user_id,
        "exp": expire,
        "type": "refresh",
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(token: str) -> TokenPayload:
    """Decode and validate JWT token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return TokenPayload(**payload)
    except JWTError as e:
        raise ValueError(f"Invalid token: {e}")
```

### FastAPI Authentication Dependency

```python
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

security = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Dependency that extracts and validates current user."""
    token = credentials.credentials

    try:
        payload = decode_token(token)

        if payload.type != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Fetch user from database
    user = await db.get(User, payload.sub)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    return user

# Optional user (for endpoints that work with or without auth)
async def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        HTTPBearer(auto_error=False)
    ),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    if not credentials:
        return None
    return await get_current_user(credentials, db)
```

### Role-Based Access Control

```python
from enum import Enum
from functools import wraps

class Role(str, Enum):
    USER = "user"
    ADMIN = "admin"
    MODERATOR = "moderator"

def require_role(required_roles: list[Role]):
    """Decorator/dependency for role-based access."""
    async def role_checker(
        user: User = Depends(get_current_user),
    ) -> User:
        if user.role not in required_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role {user.role} not authorized",
            )
        return user
    return role_checker

# Usage
@app.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    admin: User = Depends(require_role([Role.ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Only admins can delete users."""
    await db.execute(delete(User).where(User.id == user_id))
    await db.commit()
```

### Secure Login Endpoint

```python
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
router = APIRouter()

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")  # Rate limit login attempts
async def login(
    request: Request,
    data: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate user and return tokens."""
    # Find user
    user = await get_user_by_email(db, data.email)

    # Use constant-time comparison to prevent timing attacks
    if not user or not verify_password(data.password, user.password_hash):
        # Generic error to prevent user enumeration
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account disabled",
        )

    # Generate tokens
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
    )
```

### Token Refresh

```python
class RefreshRequest(BaseModel):
    refresh_token: str

@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    data: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    """Get new access token using refresh token."""
    try:
        payload = decode_token(data.refresh_token)

        if payload.type != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )

    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    # Verify user still exists and is active
    user = await db.get(User, payload.sub)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or disabled",
        )

    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
    )
```

### Logout (Token Blacklist)

```python
from redis import Redis

redis_client = Redis.from_url(os.getenv("REDIS_URL"))

def blacklist_token(token: str, expires_in: int):
    """Add token to blacklist in Redis."""
    redis_client.setex(f"blacklist:{token}", expires_in, "1")

def is_token_blacklisted(token: str) -> bool:
    """Check if token is blacklisted."""
    return redis_client.exists(f"blacklist:{token}") > 0

@router.post("/logout")
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """Logout user by blacklisting token."""
    token = credentials.credentials

    try:
        payload = decode_token(token)
        # Blacklist for remaining lifetime
        expires_in = int((payload.exp - datetime.utcnow()).total_seconds())
        blacklist_token(token, max(expires_in, 0))
    except ValueError:
        pass  # Token already invalid

    return {"message": "Logged out"}
```

## When to Use

- **User login**: Password-based authentication
- **API access**: JWT tokens
- **Service-to-service**: API keys or mTLS
- **Third-party**: OAuth2 integration

## Common Pitfalls

- **Weak passwords**: Enforce complexity requirements
- **Token storage**: Store securely (httpOnly cookies)
- **No rate limiting**: Protect against brute force
- **Session fixation**: Rotate tokens on login

## Related Patterns

- **OAuth2**: Third-party authentication
- **MFA**: Multi-factor authentication
- **Session Management**: Cookie-based sessions
