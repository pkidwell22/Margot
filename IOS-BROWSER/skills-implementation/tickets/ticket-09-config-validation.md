# Ticket 09: Add Config Validation for Skill Thresholds

**Status**: 🟡 Not Started  
**Priority**: P2 - Medium  
**Effort**: 15-20 minutes  
**Dependencies**: Ticket 05 complete  
**Created**: 2025-01-30

---

## Problem

`update_skills_config()` doesn't validate threshold values. Users can set invalid configurations that break the partitioning logic:

- `high_threshold < low_threshold` (inverted thresholds)
- Negative values
- Extremely high values that prevent any skill injection
- Non-integer values (if not caught by Pydantic)

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| update_skills_config() | `app/routers/skills.py` | ~80-120 |
| SkillsConfigUpdate model | `app/routers/skills.py` | ~20-40 |
| settings object | `app/config.py` | various |

---

## Implementation

### Step 1: Add Validation to SkillsConfigUpdate Model

**File**: `margot-backend/app/routers/skills.py`  
**Location**: Find `SkillsConfigUpdate` Pydantic model

**Before:**
```python
class SkillsConfigUpdate(BaseModel):
    high_threshold: Optional[int] = None
    low_threshold: Optional[int] = None
    inject_budget_tokens: Optional[int] = None
```

**After:**
```python
from pydantic import BaseModel, field_validator, model_validator

class SkillsConfigUpdate(BaseModel):
    high_threshold: Optional[int] = None
    low_threshold: Optional[int] = None
    inject_budget_tokens: Optional[int] = None
    
    @field_validator('high_threshold', 'low_threshold')
    @classmethod
    def validate_threshold_range(cls, v):
        if v is not None:
            if v < 0:
                raise ValueError("Threshold cannot be negative")
            if v > 1000:
                raise ValueError("Threshold cannot exceed 1000")
        return v
    
    @field_validator('inject_budget_tokens')
    @classmethod
    def validate_budget_range(cls, v):
        if v is not None:
            if v < 100:
                raise ValueError("Budget must be at least 100 tokens")
            if v > 50000:
                raise ValueError("Budget cannot exceed 50000 tokens")
        return v
    
    @model_validator(mode='after')
    def validate_threshold_relationship(self):
        # Only validate if both are being set in this update
        if self.high_threshold is not None and self.low_threshold is not None:
            if self.high_threshold <= self.low_threshold:
                raise ValueError(
                    f"high_threshold ({self.high_threshold}) must be greater than "
                    f"low_threshold ({self.low_threshold})"
                )
        return self
```

### Step 2: Add Cross-Validation with Current Settings

**File**: `margot-backend/app/routers/skills.py`  
**Location**: Inside `update_skills_config()` endpoint

The model validator only checks when both are provided in the same request. We also need to validate against current settings:

```python
@router.put("/config")
async def update_skills_config(config: SkillsConfigUpdate):
    """Update skills configuration with validation"""
    
    # Get current values
    current_high = settings.skills_high_threshold
    current_low = settings.skills_low_threshold
    
    # Determine effective values after update
    new_high = config.high_threshold if config.high_threshold is not None else current_high
    new_low = config.low_threshold if config.low_threshold is not None else current_low
    
    # Validate relationship
    if new_high <= new_low:
        raise HTTPException(
            status_code=422,
            detail=f"high_threshold ({new_high}) must be greater than low_threshold ({new_low})"
        )
    
    # Apply updates
    if config.high_threshold is not None:
        settings.skills_high_threshold = config.high_threshold
    if config.low_threshold is not None:
        settings.skills_low_threshold = config.low_threshold
    if config.inject_budget_tokens is not None:
        settings.skills_inject_budget_tokens = config.inject_budget_tokens
    
    return {
        "status": "updated",
        "config": {
            "high_threshold": settings.skills_high_threshold,
            "low_threshold": settings.skills_low_threshold,
            "inject_budget_tokens": settings.skills_inject_budget_tokens
        }
    }
```

### Step 3: Add Default Validation Constants

**File**: `margot-backend/app/services/skills/types.py`  
**Location**: Near top of file with other constants

```python
# Validation constants for skill thresholds
THRESHOLD_MIN = 0
THRESHOLD_MAX = 1000
BUDGET_MIN = 100
BUDGET_MAX = 50000

# Reasonable defaults
DEFAULT_HIGH_THRESHOLD = 120
DEFAULT_LOW_THRESHOLD = 60
DEFAULT_INJECT_BUDGET = 3000
```

---

## Testing

### Unit Tests

**File**: `margot-backend/tests/test_skills_config.py`

```python
import pytest
from pydantic import ValidationError
from app.routers.skills import SkillsConfigUpdate


class TestSkillsConfigValidation:
    
    def test_valid_config_accepted(self):
        """Valid config should pass validation"""
        config = SkillsConfigUpdate(
            high_threshold=150,
            low_threshold=50,
            inject_budget_tokens=3000
        )
        assert config.high_threshold == 150
        assert config.low_threshold == 50
    
    def test_negative_threshold_rejected(self):
        """Negative thresholds should be rejected"""
        with pytest.raises(ValidationError) as exc_info:
            SkillsConfigUpdate(high_threshold=-10)
        assert "cannot be negative" in str(exc_info.value)
    
    def test_excessive_threshold_rejected(self):
        """Thresholds over 1000 should be rejected"""
        with pytest.raises(ValidationError) as exc_info:
            SkillsConfigUpdate(high_threshold=1500)
        assert "cannot exceed 1000" in str(exc_info.value)
    
    def test_inverted_thresholds_rejected(self):
        """high <= low should be rejected"""
        with pytest.raises(ValidationError) as exc_info:
            SkillsConfigUpdate(high_threshold=50, low_threshold=100)
        assert "must be greater than" in str(exc_info.value)
    
    def test_equal_thresholds_rejected(self):
        """high == low should be rejected"""
        with pytest.raises(ValidationError) as exc_info:
            SkillsConfigUpdate(high_threshold=100, low_threshold=100)
        assert "must be greater than" in str(exc_info.value)
    
    def test_budget_too_small_rejected(self):
        """Budget under 100 tokens should be rejected"""
        with pytest.raises(ValidationError) as exc_info:
            SkillsConfigUpdate(inject_budget_tokens=50)
        assert "at least 100" in str(exc_info.value)
    
    def test_partial_update_allowed(self):
        """Updating only one field should work"""
        config = SkillsConfigUpdate(high_threshold=200)
        assert config.high_threshold == 200
        assert config.low_threshold is None
```

### API Integration Test

```python
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_api_rejects_invalid_config():
    """API should return 422 for invalid config"""
    response = client.put(
        "/api/skills/config",
        json={"high_threshold": 50, "low_threshold": 100}
    )
    assert response.status_code == 422
    assert "must be greater than" in response.json()["detail"]


def test_api_accepts_valid_config():
    """API should accept valid config"""
    response = client.put(
        "/api/skills/config",
        json={"high_threshold": 150, "low_threshold": 50}
    )
    assert response.status_code == 200
    assert response.json()["config"]["high_threshold"] == 150
```

---

## Verification Checklist

- [ ] Pydantic model validates individual field ranges
- [ ] Model validator checks high > low when both provided
- [ ] Endpoint validates against current settings for partial updates
- [ ] Clear error messages returned for validation failures
- [ ] Unit tests pass
- [ ] API tests pass

---

## Rollback Plan

No data changes. If validation is too strict, simply comment out the validators temporarily.

---

## Notes

- This prevents runtime errors from invalid configurations
- Clear error messages help users understand what's wrong
- The ticket spec called for this validation but it wasn't implemented
