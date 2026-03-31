# Uploads And Files

## Purpose

This document maps the file upload subsystem: client-side validation, backend processing, in-memory storage, and content extraction across web and iOS surfaces.

## Canonical Backend Files

### Router

- `margot-backend/app/routers/uploads.py` — upload, list, retrieve, delete, cleanup endpoints

### Service

- `margot-backend/app/services/file_processor.py` — `FileProcessor`: save, extract content, cleanup; `FileValidator`: size/type/extension validation

### Model

- `margot-backend/app/models/file_attachment.py` — `FileAttachment` database model (table defined but not actively used for storage — see Storage below)

### Migration

- `margot-backend/alembic/versions/005_add_uploaded_files_table.py` — `uploaded_files` table schema

## Active Flow

1. client validates file locally (size, extension, max count)
2. `POST /files/upload?user_id=X&conversation_id=Y` with multipart file data
3. `FileValidator.validate_file()` checks size (max 10 MB), extension, null bytes
4. `FileProcessor.save_file()` writes to `/tmp/margot-uploads/{user_id}/{file_id}_{filename}`
5. `FileProcessor.extract_content()` runs type-specific extraction:
   - text/code/JSON: UTF-8 decode (Latin-1 fallback), truncated to 10K chars
   - PDF: PyPDF2 text extraction per page
   - images: Pillow metadata analysis + base64 encoding (for downstream image editing)
   - ZIP: file listing and size calculation
6. response returned with `file_id`, extracted `text_content`, `preview_text` (500 chars), and metadata
7. file registered in-memory with TTL (default 24 hours)

## Storage

### Active: In-Memory Registry

Files are tracked in an in-memory dict (`_file_storage[file_id]`):

- structure: `{response, file_path, user_id, conversation_id, expires_at}`
- max entries: 1000 (configurable)
- TTL: 24 hours (configurable)
- maintenance runs before each upload: `prune_expired_entries()` + `enforce_max_entries()`
- **does not survive backend restarts**

### Filesystem

- path: `/tmp/margot-uploads/{user_id}/{file_id}_{sanitized_filename}`
- cleanup: `FileProcessor.cleanup_expired_files(hours)` deletes files older than threshold
- filenames sanitized: path separators removed, limited to 200 chars

### Database (defined but not actively used)

- `uploaded_files` table exists (migration 005) with columns for user_id, conversation_id, filename, mime_type, file_size_bytes, text_content, metadata (JSONB), processing_status, expires_at
- not wired into the active upload flow; in-memory registry is the current storage path

## Supported File Types

| Category | MIME Types | Extensions |
|----------|-----------|------------|
| Text | `text/plain`, `text/markdown`, `text/x-markdown`, `application/json`, `text/csv` | `.txt`, `.md`, `.json`, `.csv` |
| Code | `text/javascript`, `application/javascript`, `text/x-python`, `application/x-python-code`, `text/x-typescript` | `.py`, `.js`, `.ts`, `.tsx`, `.jsx` |
| Documents | `application/pdf` | `.pdf` |
| Images | `image/png`, `image/jpeg`, `image/gif`, `image/webp` | `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp` |
| Archives | `application/zip`, `application/x-zip-compressed` | `.zip` |

**Size limit**: 10 MB per file

## API Surface

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/files/upload` | upload single file |
| POST | `/files/upload/batch` | upload multiple files |
| GET | `/files` | list files (optional conversation filter) |
| GET | `/files/{file_id}` | retrieve file metadata |
| DELETE | `/files/{file_id}` | delete file |
| POST | `/files/cleanup` | trigger maintenance (prune expired, enforce max) |

## Client Surfaces

### Desktop / Web

- `margot-ui/src/hooks/useFileUpload.ts` — React hook: `uploadFiles()`, `removeAttachment()`, `clearAttachments()`, `getAttachmentsForMessage()`; tracks attachment states (`uploading`, `ready`, `error`)
- `margot-ui/src/services/fileUploadApi.ts` — REST client for upload endpoints
- max 5 files per message (`MAX_FILES_PER_MESSAGE`)
- client-side validation mirrors backend (extensions, size)

### iOS

- `IOS-APP/Margot/Services/AttachmentProcessor.swift` — file processing and validation
- `IOS-APP/Margot/Views/AttachmentPreviewBar.swift` — attachment preview UI with remove action
- max file size configurable via `Constants.Attachments.maxFileSizeBytes`

## Important Invariants

- in-memory registry is ephemeral — all upload state is lost on backend restart
- image uploads are base64-encoded in the `text_content` field for use with image editing APIs
- PDF extraction requires PyPDF2; failure is graceful (error in metadata, not a crash)
- `uploaded_files` database table exists but is not the active storage path
- file IDs are UUIDs; no duplicate-file detection

## Gotchas

- files disappear after 24-hour TTL regardless of conversation state
- backend restart clears all upload state; files remain on disk in `/tmp/` but are no longer tracked
- batch upload endpoint does not provide atomic success/failure — individual files can fail independently
- text content truncation to 10K chars means large documents lose tail content

## Active vs Compatibility

### Active

- `margot-backend/app/routers/uploads.py`
- `margot-backend/app/services/file_processor.py`
- in-memory file registry with TTL

### Unused

- `margot-backend/app/models/file_attachment.py` and `uploaded_files` table — schema defined but not wired into upload flow
