---
title: API Endpoint Design
category: fastapi_patterns
language: python
framework: fastapi
confidence: 1.0
---

# API Endpoint Design

## Overview

Well-designed API endpoints are intuitive, consistent, and follow RESTful conventions. FastAPI makes it easy to create documented, validated, and performant APIs.

## Benefits

- **Discoverability**: Intuitive resource URLs
- **Consistency**: Predictable patterns across endpoints
- **Documentation**: Auto-generated OpenAPI docs
- **Maintainability**: Clear separation of concerns

## Code Examples

### RESTful Resource Endpoints

```python
from fastapi import APIRouter, Depends, HTTPException, status, Query
from uuid import UUID

router = APIRouter(prefix="/users", tags=["users"])

# List resources
@router.get("/", response_model=PaginatedResponse[UserResponse])
async def list_users(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, min_length=1),
    db: AsyncSession = Depends(get_db),
):
    """List all users with pagination and optional search."""
    return await user_service.list_users(db, page, limit, search)

# Get single resource
@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific user by ID."""
    user = await user_service.get_user(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

# Create resource
@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new user."""
    return await user_service.create_user(db, data)

# Update resource (full)
@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID,
    data: UserUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update a user (full replacement)."""
    return await user_service.update_user(db, user_id, data)

# Update resource (partial)
@router.patch("/{user_id}", response_model=UserResponse)
async def patch_user(
    user_id: UUID,
    data: UserPatch,
    db: AsyncSession = Depends(get_db),
):
    """Partially update a user."""
    return await user_service.patch_user(db, user_id, data)

# Delete resource
@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Delete a user."""
    await user_service.delete_user(db, user_id)
    return None
```

### Nested Resources

```python
# /users/{user_id}/posts
@router.get("/{user_id}/posts", response_model=list[PostResponse])
async def get_user_posts(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get all posts by a specific user."""
    return await post_service.get_by_user(db, user_id)

# /users/{user_id}/posts/{post_id}
@router.get("/{user_id}/posts/{post_id}", response_model=PostResponse)
async def get_user_post(
    user_id: UUID,
    post_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific post by a user."""
    return await post_service.get_by_user_and_id(db, user_id, post_id)
```

### Actions and Non-CRUD Operations

```python
# Actions use verbs as sub-resources
@router.post("/{user_id}/activate", response_model=UserResponse)
async def activate_user(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Activate a deactivated user account."""
    return await user_service.activate(db, user_id)

@router.post("/{user_id}/send-verification")
async def send_verification_email(
    user_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Send verification email to user."""
    user = await user_service.get_user(db, user_id)
    background_tasks.add_task(email_service.send_verification, user.email)
    return {"message": "Verification email sent"}
```

### Query Parameters and Filtering

```python
from enum import Enum

class SortOrder(str, Enum):
    ASC = "asc"
    DESC = "desc"

class UserFilter(BaseModel):
    """Query parameters for filtering users."""
    status: str | None = None
    role: str | None = None
    created_after: datetime | None = None
    created_before: datetime | None = None

@router.get("/", response_model=PaginatedResponse[UserResponse])
async def list_users(
    # Pagination
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    # Sorting
    sort_by: str = Query("created_at"),
    order: SortOrder = Query(SortOrder.DESC),
    # Filtering (as dependency)
    filters: UserFilter = Depends(),
    # Database
    db: AsyncSession = Depends(get_db),
):
    """
    List users with pagination, sorting, and filtering.

    - **page**: Page number (starts at 1)
    - **limit**: Items per page (max 100)
    - **sort_by**: Field to sort by
    - **order**: Sort order (asc/desc)
    - **status**: Filter by status
    - **role**: Filter by role
    """
    return await user_service.list_users(
        db, page, limit, sort_by, order, filters
    )
```

### Versioning

```python
from fastapi import FastAPI

app = FastAPI()

# Version via URL prefix
v1_router = APIRouter(prefix="/api/v1")
v2_router = APIRouter(prefix="/api/v2")

@v1_router.get("/users")
async def get_users_v1():
    """V1: Returns basic user data."""
    return {"users": [...]}

@v2_router.get("/users")
async def get_users_v2():
    """V2: Returns extended user data with new fields."""
    return {"users": [...], "metadata": {...}}

app.include_router(v1_router)
app.include_router(v2_router)
```

### Response Headers and Status Codes

```python
from fastapi import Response

@router.get("/{user_id}")
async def get_user(
    user_id: UUID,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    user = await user_service.get_user(db, user_id)

    # Add custom headers
    response.headers["X-User-Role"] = user.role
    response.headers["Cache-Control"] = "max-age=3600"

    return user

# Different status codes
@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_user(data: UserCreate):
    ...

@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(id: UUID):
    ...
```

## When to Use

- **CRUD operations**: Standard REST patterns
- **Resource relationships**: Nested routes
- **Non-CRUD actions**: POST with action verbs
- **Bulk operations**: Separate endpoints

## Common Pitfalls

- **Verbs in URLs**: Use nouns (`/users` not `/getUsers`)
- **Inconsistent naming**: Pick plural or singular, stick with it
- **Missing status codes**: Use appropriate HTTP codes
- **Over-nesting**: Avoid `/a/{id}/b/{id}/c/{id}/d`

## Related Patterns

- **OpenAPI Documentation**: FastAPI auto-generates
- **Request Validation**: Pydantic models
- **Error Handling**: Consistent error responses
