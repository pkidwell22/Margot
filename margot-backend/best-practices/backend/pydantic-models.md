---
title: Pydantic Models
category: fastapi_patterns
language: python
framework: fastapi
confidence: 1.0
---

# Pydantic Models

## Overview

Pydantic models provide data validation, serialization, and documentation for FastAPI. They ensure type safety at runtime and generate OpenAPI schemas automatically.

## Benefits

- **Validation**: Automatic request validation
- **Serialization**: JSON encoding/decoding
- **Documentation**: Auto-generated OpenAPI schemas
- **Type Safety**: Runtime type checking

## Code Examples

### Request/Response Models

```python
from pydantic import BaseModel, Field, EmailStr
from datetime import datetime
from uuid import UUID

# Input model (what we accept)
class UserCreate(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8)

# Output model (what we return)
class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    username: str
    created_at: datetime

    model_config = {"from_attributes": True}  # ORM mode

# Update model (partial updates)
class UserUpdate(BaseModel):
    email: EmailStr | None = None
    username: str | None = Field(None, min_length=3, max_length=50)

# Usage
@app.post("/users", response_model=UserResponse)
async def create_user(data: UserCreate):
    # data is already validated
    user = await service.create_user(data)
    return user  # Automatically serialized to UserResponse
```

### Field Validation

```python
from pydantic import BaseModel, Field, field_validator
from typing import Annotated

class Product(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    price: float = Field(..., gt=0, description="Price must be positive")
    quantity: int = Field(default=0, ge=0)
    sku: str = Field(..., pattern=r'^[A-Z]{2}-\d{4}$')  # e.g., AB-1234
    tags: list[str] = Field(default_factory=list, max_length=10)

    @field_validator('name')
    @classmethod
    def name_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError('Name cannot be empty or whitespace')
        return v.strip()

    @field_validator('tags')
    @classmethod
    def lowercase_tags(cls, v: list[str]) -> list[str]:
        return [tag.lower() for tag in v]

# Annotated types for reuse
PositiveInt = Annotated[int, Field(gt=0)]
NonEmptyStr = Annotated[str, Field(min_length=1)]

class Order(BaseModel):
    quantity: PositiveInt
    product_name: NonEmptyStr
```

### Nested Models

```python
class Address(BaseModel):
    street: str
    city: str
    country: str = "USA"
    zip_code: str = Field(..., pattern=r'^\d{5}(-\d{4})?$')

class Company(BaseModel):
    name: str
    address: Address
    employees: list["Employee"] = []

class Employee(BaseModel):
    name: str
    email: EmailStr
    department: str
    company: Company | None = None

# Allow forward references
Company.model_rebuild()
```

### Discriminated Unions

```python
from typing import Literal, Union
from pydantic import BaseModel

class CreditCardPayment(BaseModel):
    type: Literal["credit_card"]
    card_number: str
    expiry: str
    cvv: str

class BankTransferPayment(BaseModel):
    type: Literal["bank_transfer"]
    account_number: str
    routing_number: str

class PayPalPayment(BaseModel):
    type: Literal["paypal"]
    email: EmailStr

# Discriminated union - type field determines which model
Payment = Annotated[
    Union[CreditCardPayment, BankTransferPayment, PayPalPayment],
    Field(discriminator="type")
]

class Order(BaseModel):
    items: list[str]
    payment: Payment  # Validates based on "type" field
```

### Custom Serialization

```python
from pydantic import BaseModel, field_serializer, computed_field
from datetime import datetime

class Article(BaseModel):
    title: str
    content: str
    created_at: datetime
    word_count: int | None = None

    @computed_field
    @property
    def reading_time(self) -> int:
        """Estimated reading time in minutes."""
        words = len(self.content.split())
        return max(1, words // 200)

    @field_serializer('created_at')
    def serialize_datetime(self, dt: datetime) -> str:
        return dt.isoformat()

    model_config = {
        "json_schema_extra": {
            "example": {
                "title": "My Article",
                "content": "Article content here...",
                "created_at": "2024-01-15T10:30:00Z",
            }
        }
    }
```

### Generic Models

```python
from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")

class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    limit: int
    has_more: bool

# Usage
@app.get("/users", response_model=PaginatedResponse[UserResponse])
async def list_users(page: int = 1, limit: int = 20):
    users, total = await service.get_users(page, limit)
    return PaginatedResponse(
        items=users,
        total=total,
        page=page,
        limit=limit,
        has_more=(page * limit) < total,
    )
```

### Model Inheritance

```python
class BaseEntity(BaseModel):
    """Base model with common fields."""
    id: UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

class User(BaseEntity):
    email: EmailStr
    username: str

class Post(BaseEntity):
    title: str
    content: str
    author_id: UUID

# Mixin for soft delete
class SoftDeleteMixin(BaseModel):
    deleted_at: datetime | None = None
    is_deleted: bool = False

class Document(BaseEntity, SoftDeleteMixin):
    name: str
    file_path: str
```

## When to Use

- **API endpoints**: Request/response validation
- **Configuration**: Settings with validation
- **Data transfer**: Between services/layers
- **Serialization**: JSON, database ORM

## Common Pitfalls

- **Mutable defaults**: Use `Field(default_factory=list)`
- **Missing orm_mode**: Enable `from_attributes` for SQLAlchemy
- **Over-validation**: Don't validate on every internal call
- **Circular imports**: Use `TYPE_CHECKING` or `model_rebuild()`

## Related Patterns

- **SQLAlchemy Models**: Map to/from Pydantic
- **Settings Management**: `pydantic-settings`
- **OpenAPI Docs**: Auto-generated from models
