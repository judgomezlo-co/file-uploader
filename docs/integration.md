# Integration Guide

This document is the entry point for any agent or service integrating with `file_uploader`.

## Base URL

```
http://localhost:8000        # local
https://api.your-domain.com  # production
```

All endpoints live under `/api/v1/`.

---

## Response Envelope

Every response — success or error — uses the same shape:

```json
{
  "success": true | false,
  "data": <object or null>,
  "error": null | { "code": "...", "message": "...", "details": [...] },
  "meta": {
    "request_id": "uuid",
    "timestamp": "2026-06-24T10:00:00Z",
    "api_version": "v1"
  }
}
```

**Decision rule for agents:** check `success` first. If `false`, read `error.code` to determine the action. Never parse `error.message` programmatically — it is human-readable text that may change.

Paginated list endpoints add a `pagination` key at the root level instead of wrapping in `data`:

```json
{
  "success": true,
  "data": [...],
  "pagination": { "page": 1, "page_size": 20, "total_items": 150, "total_pages": 8, "has_next": true, "has_previous": false },
  "meta": { ... }
}
```

---

## Authentication

Two methods are supported and can be used interchangeably:

| Method | Header | Use case |
|---|---|---|
| JWT Bearer | `Authorization: Bearer <token>` | Human login sessions |
| API Key | `X-API-Key: <raw_key>` | Agent / service-to-service |

**JWT tokens** expire after `JWT_EXPIRATION_MINUTES` (default: 60 min). Re-authenticate via `POST /api/v1/auth/login`.

**API keys** have scopes. If a key is missing a required scope, the response is `403 ADMIN_INSUFFICIENT_PERMISSIONS`. See [auth.md](auth.md) for the full auth flow.

---

## Upload Flow (step by step)

1. **Authenticate** — obtain a JWT or have an API key with scope `uploads:write`.

2. **POST /api/v1/uploads** with `multipart/form-data`:

   | Field | Type | Required | Notes |
   |---|---|---|---|
   | `file` | binary | yes | Any format |
   | `project_type` | string | yes | Matches a configured schema |
   | `file_type` | string | yes | Matches a configured schema |
   | `sheet_name` | string | no | XLSX only. Omit to use first sheet |

3. **Read the response:**
   - `data.status` → `VALIDATED` (passed) or `FAILED` (validation errors found)
   - The file is **always saved to S3** regardless of validation result
   - `data.validation_result.errors` → list of specific validation failures
   - `data.validation_result.warnings` → non-blocking notices (e.g. no schema defined)
   - `data.sheet_info.fuzzy_matched` → `true` means the sheet name was resolved via fuzzy matching

4. **On UPLOAD_SHEET_NOT_FOUND:** the `error.details[0].available_sheets` array contains the valid sheet names. Retry with one of those values.

---

## Idempotency

This API does not implement idempotency keys. Each request creates a new upload log entry. If you need to retry, check `GET /api/v1/uploads` for duplicates before retrying.

---

## Date Format

All timestamps are ISO 8601 with UTC timezone:

```
2026-06-24T10:00:00Z   ✓
2026-06-24 10:00:00    ✗
```

---

## HTTP Status Codes Used

| Code | Meaning |
|---|---|
| 200 | Success |
| 401 | Missing or invalid credentials |
| 403 | Valid credentials but insufficient scope |
| 404 | Resource not found |
| 409 | Conflict (duplicate resource) |
| 413 | File exceeds MAX_FILE_SIZE_MB |
| 422 | Request validation failed (wrong types, missing fields) |
