# Ticket 11: Wire settings.skills_dir to SkillsManager Singleton

**Status**: 🟡 Not Started  
**Priority**: P3 - Low  
**Effort**: 10-15 minutes  
**Dependencies**: None  
**Created**: 2025-01-30

---

## Problem

`get_skills_manager()` creates the singleton without using `settings.skills_dir`, so changing the skills directory in configuration has no effect. The path is likely hardcoded or uses a default.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| get_skills_manager() | `app/services/skills_manager.py` | ~250-280 |
| SkillsManager.__init__ | `app/services/skills_manager.py` | ~30-50 |
| skills_dir setting | `app/config.py` | varies |

---

## Current Implementation (Likely)

```python
# In skills_manager.py

_skills_manager: Optional[SkillsManager] = None

def get_skills_manager() -> SkillsManager:
    global _skills_manager
    if _skills_manager is None:
        _skills_manager = SkillsManager()  # ❌ No path passed
        # or
        _skills_manager = SkillsManager("skills/")  # ❌ Hardcoded path
    return _skills_manager
```

---

## Implementation

### Step 1: Update get_skills_manager() to Use Settings

**File**: `margot-backend/app/services/skills_manager.py`  
**Location**: `get_skills_manager()` function

```python
from app.config import settings

_skills_manager: Optional[SkillsManager] = None

def get_skills_manager() -> SkillsManager:
    """Get or create the SkillsManager singleton using configured path"""
    global _skills_manager
    if _skills_manager is None:
        skills_dir = settings.skills_dir  # Use configured path
        _skills_manager = SkillsManager(skills_dir=skills_dir)
        logger.info(f"Initialized SkillsManager with path: {skills_dir}")
    return _skills_manager
```

### Step 2: Ensure settings.skills_dir Exists in Config

**File**: `margot-backend/app/config.py`  
**Location**: Settings class

```python
class Settings(BaseSettings):
    # ... existing fields
    
    # Skills configuration
    skills_dir: str = "skills/"  # Default relative to project root
    skills_high_threshold: int = 120
    skills_low_threshold: int = 60
    skills_inject_budget_tokens: int = 3000
    enable_skills_v2: bool = True
```

### Step 3: Add Path Resolution (Optional Enhancement)

If skills_dir can be relative or absolute, add resolution logic:

```python
from pathlib import Path

def get_skills_manager() -> SkillsManager:
    global _skills_manager
    if _skills_manager is None:
        skills_dir = settings.skills_dir
        
        # Resolve relative paths from project root
        skills_path = Path(skills_dir)
        if not skills_path.is_absolute():
            # Resolve relative to project root
            project_root = Path(__file__).parent.parent.parent
            skills_path = project_root / skills_dir
        
        if not skills_path.exists():
            logger.warning(f"Skills directory not found: {skills_path}")
            skills_path.mkdir(parents=True, exist_ok=True)
        
        _skills_manager = SkillsManager(skills_dir=str(skills_path))
        logger.info(f"Initialized SkillsManager with path: {skills_path}")
    
    return _skills_manager
```

### Step 4: Add Reset Function for Testing

```python
def reset_skills_manager():
    """Reset singleton for testing or config changes"""
    global _skills_manager
    _skills_manager = None
    logger.info("SkillsManager singleton reset")
```

---

## Testing

### Unit Test

**File**: `margot-backend/tests/test_skills_manager.py`

```python
import pytest
from unittest.mock import patch
from pathlib import Path
from app.services.skills_manager import get_skills_manager, reset_skills_manager


class TestSkillsManagerSingleton:
    
    def setup_method(self):
        reset_skills_manager()
    
    def test_uses_settings_skills_dir(self):
        """Singleton should use configured skills_dir"""
        
        with patch('app.services.skills_manager.settings') as mock_settings:
            mock_settings.skills_dir = "/custom/skills/path"
            
            manager = get_skills_manager()
            
            # Verify the manager was initialized with the configured path
            assert str(manager.skills_dir) == "/custom/skills/path"
    
    def test_singleton_returns_same_instance(self):
        """Multiple calls should return same instance"""
        
        manager1 = get_skills_manager()
        manager2 = get_skills_manager()
        
        assert manager1 is manager2
    
    def test_reset_creates_new_instance(self):
        """reset_skills_manager() should allow new instance"""
        
        manager1 = get_skills_manager()
        reset_skills_manager()
        manager2 = get_skills_manager()
        
        assert manager1 is not manager2
```

---

## Verification Checklist

- [ ] `get_skills_manager()` reads `settings.skills_dir`
- [ ] Path passed to `SkillsManager()` constructor
- [ ] Relative paths resolved correctly
- [ ] Missing directory handled gracefully
- [ ] Unit tests pass
- [ ] Skills load from configured directory

---

## Rollback Plan

No functional impact if reverted - skills will use default/hardcoded path. This is a configurability fix.

---

## Notes

- Low priority - only matters if you want to configure a non-default skills directory
- Useful for testing with different skill sets
- Enables deployment flexibility (different skill dirs per environment)
