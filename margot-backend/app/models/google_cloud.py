"""
Google Cloud connection models for managing multiple OAuth connections per user.
"""

from pydantic import BaseModel, ConfigDict, Field
from typing import List, Optional
from datetime import datetime
import uuid


class GoogleCloudConnectionBase(BaseModel):
    """Base model for Google Cloud connection."""
    name: str = Field(..., min_length=1, max_length=100, description="User-defined connection name")
    description: Optional[str] = Field(None, description="Optional connection description")
    connection_type: str = Field(default="custom", description="Connection type: marketing, productivity, or custom")


class GoogleCloudConnection(BaseModel):
    """Complete Google Cloud connection model with all fields."""
    id: uuid.UUID
    user_id: str
    name: str
    description: Optional[str]
    connection_type: str  # "marketing", "productivity", "custom"
    google_email: str
    google_user_id: Optional[str]
    scopes: List[str]
    is_active: bool
    is_default: bool
    last_used_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    # Note: refresh_token, access_token, and token_expiry are intentionally
    # excluded from this model as they contain sensitive data

    model_config = ConfigDict(from_attributes=True)


class GoogleCloudConnectionWithTokens(GoogleCloudConnection):
    """Extended model including sensitive token fields (for internal use only)."""
    refresh_token: str
    access_token: Optional[str] = None
    token_expiry: Optional[datetime] = None


class ConnectionCreate(BaseModel):
    """Request model for creating a new Google Cloud connection."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    connection_type: str = Field(default="custom")
    scopes: Optional[List[str]] = None


class ConnectionUpdate(BaseModel):
    """Request model for updating an existing connection."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None


class ConnectionListResponse(BaseModel):
    """Response model for listing connections."""
    connections: List[GoogleCloudConnection]


class OAuthStartRequest(BaseModel):
    """Request model for starting OAuth flow."""
    connection_name: str = Field(..., min_length=1, max_length=100)
    connection_type: str = Field(default="custom")
    scopes: Optional[List[str]] = None


class OAuthStartResponse(BaseModel):
    """Response model for OAuth start endpoint."""
    authorization_url: str
    state_token: str


class OAuthCallbackRequest(BaseModel):
    """Request model for OAuth callback."""
    code: str
    state: str


class OAuthCallbackResponse(BaseModel):
    """Response model for OAuth callback."""
    success: bool
    connection: GoogleCloudConnection
    message: Optional[str] = None
