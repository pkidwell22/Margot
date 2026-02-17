# CLEANUP-11: Python Runtime Upgrade (3.9 -> 3.11)

**Priority**: P1  
**Estimated Time**: 1-2 days  
**Risk**: MEDIUM-HIGH — environment + dependency compatibility

---

## Objective

Upgrade backend runtime from Python 3.9 to Python 3.11 to move onto a supported baseline and reduce dependency incompatibility risk.

---

## Scope

### 1) Runtime and tooling updates

- Update documented Python version targets.
- Rebuild virtualenv and refresh lock/pinned dependencies as needed.
- Use Python **3.11.x** as the backend target (not 3.12+ for this ticket).
- If `python3.11` is missing locally, install it before environment rebuild (for example via `uv python install 3.11`).
- Recreate backend venv with 3.11 (fresh interpreter, clean site-packages).

### 2) Dependency compatibility pass

- Validate critical packages (FastAPI, SQLAlchemy, Google libs, pytest plugins).
- Resolve version pin conflicts surfaced by Python 3.11.

### 3) Remove 3.9-only compatibility shims

- Remove Python 3.9 compatibility shim logic tied to `importlib.metadata.packages_distributions` in:
  - `app/main.py`
  - `app/mcp/google_cloud_mcp_server.py`
- Remove/update nearby comments/log lines that claim "Python 3.9 compatible" in runtime paths.

### 4) CI/local command validation

- Confirm backend startup and test commands work under Python 3.11.

### 5) Execution guardrails (no freestyle)

- Do not change non-backend runtimes (Node, iOS, desktop toolchain).
- Do not introduce broad architecture refactors under the runtime-upgrade umbrella.
- Keep behavior identical except for compatibility-driven changes.
- If docs are touched, do not reintroduce legacy iOS path references (`Margot/`); use `IOS-APP/`.

---

## Verification

```bash
cd margot-backend
python3.11 -V
rm -rf venv
python3.11 -m venv venv
./venv/bin/python -V
./venv/bin/python -m pip install -r requirements.txt
./venv/bin/python -c "from app.main import app; print('import ok')"
./venv/bin/python -m pytest tests/ -q --tb=short --ignore=tests/e2e --ignore=tests/integration
```

Acceptance:

- Backend imports and starts on Python 3.11.
- Unit baseline remains green.
- Deprecated Python-runtime warnings tied to 3.9 support are eliminated.
- `app/main.py` and `app/mcp/google_cloud_mcp_server.py` no longer contain Python 3.9 `packages_distributions` shim logic.

---

## Out of Scope

- Non-backend runtimes (Node/iOS toolchains)
- Broad architecture refactors unrelated to compatibility
