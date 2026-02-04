# Ticket 12: Skills V2 Follow-up Fixes

**Priority**: Low  
**Effort**: 30 minutes  
**Dependencies**: Skills V2 implementation complete

---

## Overview

Minor polish items identified during implementation review. None are blockers, but improve code quality and complete the spec.

---

## Tasks

### 1. Add `skill_names` Property to SkillSelectionResult

The spec references `selection.skill_names` but it's not implemented. Agent code uses list comprehensions as workaround.

**File**: `app/services/skills/types.py`

```python
@dataclass
class SkillSelectionResult:
    # ... existing fields ...

    @property
    def skill_names(self) -> List[str]:
        """Names of selected skills."""
        return [s.name for s in self.selected]
```

Then update agent code to use it:

**File**: `app/services/browser_control/agent.py`

```python
# Before
old_skills = [s.name for s in self._current_skill_selection.selected] if self._current_skill_selection else []

# After
old_skills = self._current_skill_selection.skill_names if self._current_skill_selection else []
```

---

### 2. Wire Up Orchestrator Re-evaluation Hooks (Optional)

The `should_reeval_skills()` and `reeval_skills()` methods exist but aren't called by the orchestrator. This enables dynamic skill switching when the browser navigates to a new domain.

**File**: `app/services/browser_control/orchestrator.py`

Add callback in loop execution:

```python
async def _execute_loop(self, loop_task: LoopTask, ...) -> LoopResult:
    # ... existing code ...
    
    for iteration in range(loop_task.max_iterations):
        # Get current URL for re-eval check
        current_url = await self._get_current_url()
        
        # Check if skills should be re-evaluated (V2 only)
        if hasattr(self, 'browser_agent') and self.browser_agent:
            if self.browser_agent.should_reeval_skills(current_url, loop_failed=last_iteration_failed):
                new_context = self.browser_agent.reeval_skills(loop_task.task, current_url)
                self.skill_content = new_context
        
        # ... rest of loop ...
```

**Note**: This requires passing the BrowserAgent to the orchestrator or adding a callback. Can defer to v2 if architecture changes are needed.

---

### 3. Create validate_skills.py Script

Add validation script for CI/pre-commit hooks.

**File**: `scripts/validate_skills.py`

```python
#!/usr/bin/env python3
"""
Validate all skill files in the skills directory.

Usage:
    python scripts/validate_skills.py
    python scripts/validate_skills.py --strict  # Fail on warnings
"""

import sys
import re
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.skills_manager import SkillsManager, SkillValidationError


def validate_skills(skills_dir: str = "skills", strict: bool = False) -> bool:
    """
    Validate all skills in directory.
    
    Returns True if all valid, False if errors found.
    """
    skills_path = Path(skills_dir)
    if not skills_path.exists():
        print(f"❌ Skills directory not found: {skills_dir}")
        return False
    
    manager = SkillsManager(skills_dir)
    errors = []
    warnings = []
    
    for item in skills_path.iterdir():
        if not item.is_dir():
            continue
        
        skill_md = item / "SKILL.md"
        if not skill_md.exists():
            warnings.append(f"⚠️  {item.name}: No SKILL.md found")
            continue
        
        try:
            metadata = manager._parse_skill_metadata(skill_md)
            manager._validate_skill(item, metadata)
            
            # Additional V2 checks
            if not metadata.triggers:
                warnings.append(f"⚠️  {item.name}: No triggers defined")
            if not metadata.domains and not metadata.url_patterns:
                warnings.append(f"⚠️  {item.name}: No domains or url_patterns defined")
            
            print(f"✅ {metadata.name}: Valid")
            
        except SkillValidationError as e:
            errors.append(f"❌ {item.name}: {e}")
        except Exception as e:
            errors.append(f"❌ {item.name}: Unexpected error: {e}")
    
    # Print summary
    print("\n" + "=" * 50)
    
    if warnings:
        print("\nWarnings:")
        for w in warnings:
            print(f"  {w}")
    
    if errors:
        print("\nErrors:")
        for e in errors:
            print(f"  {e}")
        return False
    
    if strict and warnings:
        print("\n❌ Strict mode: Failing due to warnings")
        return False
    
    print(f"\n✅ All skills valid ({len(manager.skills)} found)")
    return True


if __name__ == "__main__":
    strict = "--strict" in sys.argv
    success = validate_skills(strict=strict)
    sys.exit(0 if success else 1)
```

Make executable:
```bash
chmod +x scripts/validate_skills.py
```

---

## Testing

```bash
# Test skill_names property
python -c "
from app.services.skills import SkillSelectionResult, AgentType
result = SkillSelectionResult(
    task='test', url=None, agent_type=AgentType.BROWSER,
    budget_tokens=2000, remaining_budget=2000
)
print('skill_names:', result.skill_names)  # Should be []
"

# Test validation script
python scripts/validate_skills.py
python scripts/validate_skills.py --strict
```

---

## Success Criteria

- [ ] `result.skill_names` works without AttributeError
- [ ] Agent code uses property instead of list comprehension
- [ ] `validate_skills.py` runs and validates existing skills
- [ ] (Optional) Orchestrator calls re-eval hooks on domain change
