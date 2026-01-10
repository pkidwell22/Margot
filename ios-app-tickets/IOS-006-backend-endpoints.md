# IOS-006: Backend Mobile Endpoints

**Status**: 🔲 Not Started  
**Effort**: 2-3 hours  
**Priority**: P1 (Required for Push)  
**Dependencies**: None (can be done in parallel with iOS work)

---

## Objective

Add FastAPI endpoints and APNs integration to the Margot backend to support the iOS companion app, including device registration and push notification sending.

---

## Overview

New components needed:
1. Device registration endpoint (`/api/mobile/register-device`)
2. APNs service for sending push notifications
3. Database table for device tokens
4. Integration points to trigger notifications on task completion

---

## Tasks

### 1. Database Migration

Create new migration for device tokens.

Create `margot-backend/alembic/versions/xxx_add_device_tokens.py`:

```python
"""Add device tokens table

Revision ID: xxx
Revises: previous_revision
Create Date: 2025-12-06
"""
from alembic import op
import sqlalchemy as sa

revision = 'xxx'
down_revision = 'previous_revision'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        'device_tokens',
        sa.Column('id', sa.UUID(), nullable=False, primary_key=True),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('device_token', sa.String(255), nullable=False, unique=True),
        sa.Column('platform', sa.String(50), nullable=False),  # 'ios', 'android'
        sa.Column('app_version', sa.String(50), nullable=True),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), onupdate=sa.func.now()),
        sa.Index('idx_device_tokens_user', 'user_id'),
        sa.Index('idx_device_tokens_active', 'user_id', 'is_active'),
    )

def downgrade():
    op.drop_table('device_tokens')
```

### 2. Device Token Model

Create `margot-backend/app/models/device_token.py`:

```python
"""Device token model for push notifications."""
from sqlalchemy import Column, String, Boolean, DateTime, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid

from app.database import Base


class DeviceToken(Base):
    """Stores device tokens for push notifications."""
    
    __tablename__ = "device_tokens"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(String(255), nullable=False, index=True)
    device_token = Column(String(255), nullable=False, unique=True)
    platform = Column(String(50), nullable=False)  # 'ios' or 'android'
    app_version = Column(String(50), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    __table_args__ = (
        Index('idx_device_tokens_active', 'user_id', 'is_active'),
    )
```

### 3. APNs Service

Create `margot-backend/app/services/apns_service.py`:

```python
"""Apple Push Notification service integration."""
import asyncio
import json
import jwt
import time
import httpx
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class APNsService:
    """Service for sending push notifications via Apple Push Notification service."""
    
    # APNs endpoints
    APNS_PRODUCTION = "https://api.push.apple.com"
    APNS_SANDBOX = "https://api.sandbox.push.apple.com"
    
    def __init__(self):
        self.key_path = settings.apns_key_path
        self.key_id = settings.apns_key_id
        self.team_id = settings.apns_team_id
        self.bundle_id = settings.apns_bundle_id
        self.use_sandbox = settings.apns_use_sandbox
        
        self._token: Optional[str] = None
        self._token_timestamp: float = 0
        
    @property
    def base_url(self) -> str:
        return self.APNS_SANDBOX if self.use_sandbox else self.APNS_PRODUCTION
    
    def _generate_token(self) -> str:
        """Generate JWT token for APNs authentication."""
        # Token is valid for 1 hour, regenerate if older than 50 minutes
        if self._token and (time.time() - self._token_timestamp) < 3000:
            return self._token
        
        key_path = Path(self.key_path)
        if not key_path.exists():
            raise FileNotFoundError(f"APNs key not found: {self.key_path}")
        
        with open(key_path, 'r') as f:
            private_key = f.read()
        
        headers = {
            "alg": "ES256",
            "kid": self.key_id
        }
        
        payload = {
            "iss": self.team_id,
            "iat": int(time.time())
        }
        
        self._token = jwt.encode(payload, private_key, algorithm="ES256", headers=headers)
        self._token_timestamp = time.time()
        
        return self._token
    
    async def send_notification(
        self,
        device_token: str,
        title: str,
        body: str,
        subtitle: Optional[str] = None,
        badge: Optional[int] = None,
        sound: str = "default",
        category: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
        priority: int = 10,  # 10 = immediate, 5 = normal
    ) -> bool:
        """
        Send a push notification to a single device.
        
        Args:
            device_token: The APNs device token
            title: Notification title
            body: Notification body text
            subtitle: Optional subtitle
            badge: Optional badge count
            sound: Sound name or "default"
            category: Notification category for actions
            data: Custom data payload
            priority: Delivery priority (5 or 10)
            
        Returns:
            True if sent successfully, False otherwise
        """
        url = f"{self.base_url}/3/device/{device_token}"
        
        # Build payload
        alert = {"title": title, "body": body}
        if subtitle:
            alert["subtitle"] = subtitle
        
        aps = {"alert": alert, "sound": sound}
        if badge is not None:
            aps["badge"] = badge
        if category:
            aps["category"] = category
        
        payload = {"aps": aps}
        if data:
            payload.update(data)
        
        # Headers
        headers = {
            "authorization": f"bearer {self._generate_token()}",
            "apns-topic": self.bundle_id,
            "apns-priority": str(priority),
            "apns-push-type": "alert",
        }
        
        try:
            async with httpx.AsyncClient(http2=True) as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    logger.info(f"Push sent successfully to {device_token[:20]}...")
                    return True
                else:
                    error = response.json() if response.content else {}
                    logger.error(f"APNs error {response.status_code}: {error}")
                    
                    # Handle invalid tokens
                    if response.status_code == 410:  # Unregistered
                        logger.warning(f"Device token invalid/unregistered: {device_token[:20]}...")
                        # TODO: Mark token as inactive in database
                    
                    return False
                    
        except Exception as e:
            logger.error(f"Failed to send push notification: {e}")
            return False
    
    async def send_to_user(
        self,
        user_id: str,
        title: str,
        body: str,
        db_session,
        **kwargs
    ) -> int:
        """
        Send notification to all active devices for a user.
        
        Returns:
            Number of successful sends
        """
        from sqlalchemy import select
        from app.models.device_token import DeviceToken
        
        # Get all active tokens for user
        result = await db_session.execute(
            select(DeviceToken)
            .where(DeviceToken.user_id == user_id)
            .where(DeviceToken.is_active == True)
            .where(DeviceToken.platform == "ios")
        )
        tokens = result.scalars().all()
        
        if not tokens:
            logger.info(f"No active devices for user {user_id}")
            return 0
        
        # Send to all devices
        success_count = 0
        for token in tokens:
            if await self.send_notification(token.device_token, title, body, **kwargs):
                success_count += 1
        
        return success_count


# Singleton instance
_apns_service: Optional[APNsService] = None

def get_apns_service() -> APNsService:
    global _apns_service
    if _apns_service is None:
        _apns_service = APNsService()
    return _apns_service
```

### 4. Config Updates

Add to `margot-backend/app/config.py`:

```python
# APNs Configuration
apns_key_path: str = Field(
    default="secrets/apns_key.p8",
    env="APNS_KEY_PATH"
)
apns_key_id: str = Field(
    default="",
    env="APNS_KEY_ID"
)
apns_team_id: str = Field(
    default="",
    env="APNS_TEAM_ID"
)
apns_bundle_id: str = Field(
    default="com.mountainmeadowsystems.margot",
    env="APNS_BUNDLE_ID"
)
apns_use_sandbox: bool = Field(
    default=True,
    env="APNS_USE_SANDBOX"
)
```

Add to `.env`:

```bash
# APNs Configuration
APNS_KEY_PATH=secrets/AuthKey_XXXXXXXXXX.p8
APNS_KEY_ID=XXXXXXXXXX
APNS_TEAM_ID=YYYYYYYYYY
APNS_BUNDLE_ID=com.mountainmeadowsystems.margot
APNS_USE_SANDBOX=true
```

### 5. Mobile Router

Create `margot-backend/app/routers/mobile.py`:

```python
"""Mobile app endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from pydantic import BaseModel
from typing import Optional
import uuid
import logging

from app.database import get_db_session
from app.models.device_token import DeviceToken
from app.services.apns_service import get_apns_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mobile", tags=["mobile"])


class DeviceRegistrationRequest(BaseModel):
    device_token: str
    user_id: str
    platform: str = "ios"
    app_version: Optional[str] = None


class DeviceRegistrationResponse(BaseModel):
    success: bool
    message: str


class TestPushRequest(BaseModel):
    user_id: str
    title: str = "Test Notification"
    body: str = "This is a test push from Margot"


@router.post("/register-device", response_model=DeviceRegistrationResponse)
async def register_device(
    request: DeviceRegistrationRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Register a device for push notifications.
    
    Called by iOS app on launch with the APNs device token.
    Updates existing token or creates new registration.
    """
    try:
        # Check if token already exists
        result = await db.execute(
            select(DeviceToken).where(DeviceToken.device_token == request.device_token)
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            # Update existing registration
            await db.execute(
                update(DeviceToken)
                .where(DeviceToken.device_token == request.device_token)
                .values(
                    user_id=request.user_id,
                    app_version=request.app_version,
                    is_active=True
                )
            )
            logger.info(f"Updated device registration for user {request.user_id}")
        else:
            # Create new registration
            new_token = DeviceToken(
                id=uuid.uuid4(),
                device_token=request.device_token,
                user_id=request.user_id,
                platform=request.platform,
                app_version=request.app_version,
                is_active=True
            )
            db.add(new_token)
            logger.info(f"Created device registration for user {request.user_id}")
        
        await db.commit()
        
        return DeviceRegistrationResponse(
            success=True,
            message="Device registered successfully"
        )
        
    except Exception as e:
        logger.error(f"Device registration failed: {e}")
        await db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/unregister-device")
async def unregister_device(
    device_token: str,
    db: AsyncSession = Depends(get_db_session)
):
    """Mark a device token as inactive."""
    await db.execute(
        update(DeviceToken)
        .where(DeviceToken.device_token == device_token)
        .values(is_active=False)
    )
    await db.commit()
    
    return {"success": True}


@router.post("/test-push")
async def test_push(
    request: TestPushRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Send a test push notification to a user.
    
    For development/debugging purposes.
    """
    apns = get_apns_service()
    
    count = await apns.send_to_user(
        user_id=request.user_id,
        title=request.title,
        body=request.body,
        db_session=db,
        data={"action_type": "test"}
    )
    
    return {
        "success": count > 0,
        "devices_notified": count
    }
```

### 6. Register Router in Main

Update `margot-backend/app/main.py`:

```python
from app.routers import mobile

# Add to router registration
app.include_router(mobile.router, prefix="/api")
```

### 7. Notification Helper Functions

Create `margot-backend/app/services/notification_helpers.py`:

```python
"""Helper functions for sending notifications at key points."""
import logging
from typing import Optional

from app.services.apns_service import get_apns_service

logger = logging.getLogger(__name__)


async def notify_task_complete(
    user_id: str,
    task_type: str,
    title: str,
    body: str,
    conversation_id: Optional[str] = None,
    db_session = None
):
    """
    Send notification when an async task completes.
    
    Called from various services when long-running tasks finish.
    """
    if db_session is None:
        logger.warning("No db session for notification - skipping push")
        return
    
    apns = get_apns_service()
    
    await apns.send_to_user(
        user_id=user_id,
        title=title,
        body=body,
        db_session=db_session,
        data={
            "action_type": task_type,
            "conversation_id": conversation_id
        }
    )


async def notify_deep_research_complete(
    user_id: str,
    query: str,
    conversation_id: str,
    db_session
):
    """Notify when deep research finishes."""
    await notify_task_complete(
        user_id=user_id,
        task_type="deep_research_complete",
        title="Research Complete",
        body=f"Your research on '{query[:50]}...' is ready",
        conversation_id=conversation_id,
        db_session=db_session
    )


async def notify_email_sent(
    user_id: str,
    subject: str,
    recipient: str,
    conversation_id: str,
    db_session
):
    """Notify when an email is sent."""
    await notify_task_complete(
        user_id=user_id,
        task_type="email_sent",
        title="Email Sent",
        body=f"'{subject}' sent to {recipient}",
        conversation_id=conversation_id,
        db_session=db_session
    )


async def notify_file_created(
    user_id: str,
    filename: str,
    conversation_id: str,
    db_session
):
    """Notify when a file is created."""
    await notify_task_complete(
        user_id=user_id,
        task_type="file_created",
        title="File Created",
        body=f"Created: {filename}",
        conversation_id=conversation_id,
        db_session=db_session
    )
```

### 8. Integration Points

Add notification calls to existing services. Example for email:

In `margot-backend/app/mcp/tools/gmail_tools.py` (or wherever email sending is handled):

```python
from app.services.notification_helpers import notify_email_sent

# After successfully sending email:
await notify_email_sent(
    user_id=user_id,
    subject=email_subject,
    recipient=recipient_email,
    conversation_id=conversation_id,
    db_session=db
)
```

---

## Requirements

Add to `margot-backend/requirements.txt`:

```
PyJWT>=2.8.0
httpx[http2]>=0.25.0
```

---

## Verification

### Success Criteria

- [ ] `/api/mobile/register-device` accepts device tokens
- [ ] Tokens are stored in database
- [ ] `/api/mobile/test-push` sends notification successfully
- [ ] Notifications arrive on iOS device
- [ ] Invalid tokens are handled gracefully

### Test Commands

```bash
# Register a device (test)
curl -X POST http://localhost:8000/api/mobile/register-device \
  -H "Content-Type: application/json" \
  -d '{"device_token": "test123", "user_id": "patrick", "platform": "ios"}'

# Send test push
curl -X POST http://localhost:8000/api/mobile/test-push \
  -H "Content-Type: application/json" \
  -d '{"user_id": "patrick", "title": "Test", "body": "Hello from Margot!"}'
```

---

## Security Notes

- APNs key file (`.p8`) should be in `.gitignore`
- Store key in `secrets/` directory
- Use sandbox endpoint during development
- Switch to production endpoint for App Store release

---

## Files Modified/Created

**New Files:**
- `app/models/device_token.py`
- `app/services/apns_service.py`
- `app/services/notification_helpers.py`
- `app/routers/mobile.py`
- `alembic/versions/xxx_add_device_tokens.py`

**Modified Files:**
- `app/config.py` - APNs settings
- `app/main.py` - Register mobile router
- `.env` - APNs credentials
- `requirements.txt` - PyJWT, httpx

---

## Next Steps

After completing all iOS tickets:
1. Test end-to-end flow
2. Submit to TestFlight for beta testing
3. Iterate on UX based on real usage
