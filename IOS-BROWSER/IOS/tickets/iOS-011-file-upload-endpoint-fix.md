# iOS-011: Fix File Upload Endpoint Path (CRITICAL)

## Overview
The iOS app posts to `/api/files` but the backend expects `/api/files/upload`. Every file upload currently returns 404.

## Priority
🔴 **P0 - CRITICAL** - File uploads are completely broken

## Estimated Effort
5 minutes

## Dependencies
None - standalone fix

---

## Problem

**Current (Broken):**
```swift
// Constants.swift
static let filesEndpoint = "/api/files"

// APIClient.swift - uploadFile()
var components = URLComponents(
    url: baseURL.appendingPathComponent(Constants.API.filesEndpoint),  // /api/files
    resolvingAgainstBaseURL: false
)!
```

**Backend Expects:**
```python
# uploads.py
router = APIRouter(prefix="/files", tags=["files"])

@router.post("/upload", response_model=FileUploadResponse)  # Full: /api/files/upload
```

---

## Solution

### Option A: Fix Constants (Recommended)
```swift
// Constants.swift
enum API {
    // ...
    static let filesEndpoint = "/api/files"
    static let filesUploadEndpoint = "/api/files/upload"  // ADD THIS
}
```

Then update `APIClient.swift`:
```swift
func uploadFile(_ attachment: PendingAttachment, userId: String = "default") async throws -> FileUploadResponse {
    var components = URLComponents(
        url: baseURL.appendingPathComponent(Constants.API.filesUploadEndpoint),  // CHANGE THIS
        resolvingAgainstBaseURL: false
    )!
    // ... rest unchanged
}
```

### Option B: Inline Fix
```swift
// APIClient.swift - uploadFile()
var components = URLComponents(
    url: baseURL.appendingPathComponent("/api/files/upload"),  // Direct path
    resolvingAgainstBaseURL: false
)!
```

---

## Files to Modify
1. `Utilities/Constants.swift` - Add `filesUploadEndpoint`
2. `Services/APIClient.swift` - Use correct endpoint in `uploadFile()`

---

## Testing
1. Launch app
2. Attach a photo or file
3. Send message
4. Verify upload succeeds (no 404)
5. Verify file is processed by backend

---

## Acceptance Criteria
- [ ] File uploads return 200/201, not 404
- [ ] Uploaded files appear in backend storage
- [ ] File IDs are correctly returned and used in chat requests
