# Error Codes Reference

All errors follow this shape in the response body:

```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable description.",
    "details": [...]
  }
}
```

---

## Auth

| Code | HTTP | Cause | Recommended action |
|---|---|---|---|
| `AUTH_INVALID_CREDENTIALS` | 401 | Wrong email/password, expired token, or invalid/revoked API key | Re-authenticate or request a new key |
| `AUTH_INSUFFICIENT_PERMISSIONS` | 403 | API key is missing a required scope | Request a key with the correct scopes |
| `VALIDATION_ERROR` | 422 | Request body or query params failed type validation | Fix the field listed in `error.details[].field` |

---

## Uploads

| Code | HTTP | Cause | Recommended action |
|---|---|---|---|
| `UPLOAD_FILE_TOO_LARGE` | 413 | File exceeds `MAX_FILE_SIZE_MB` | Reduce file size or ask admin to increase the limit |
| `UPLOAD_SHEET_NOT_FOUND` | 422 | `sheet_name` provided but no match found above fuzzy threshold | Use one of the names in `error.details[0].available_sheets` |

---

## Validation (inside `data.validation_result.errors`, not HTTP errors)

These appear inside a successful upload response (`200 OK`) when validation fails. The file is still saved.

| Code | Cause |
|---|---|
| `VALIDATION_COLUMN_MISSING` | One or more required columns are absent. `details.missing` lists them |
| `VALIDATION_NULL_THRESHOLD_EXCEEDED` | A column has more nulls than its configured threshold |
| `VALIDATION_SCHEMA_NOT_FOUND` | No schema defined for this project_type + file_type (warning, not error) |
| `VALIDATION_READ_ERROR` | The file could not be parsed (corrupted, wrong format) |

---

## Admin

| Code | HTTP | Cause |
|---|---|---|
| `ADMIN_SCHEMA_NOT_FOUND` | 404 | Schema ID does not exist or is deleted |
| `ADMIN_KEY_NOT_FOUND` | 404 | API key ID does not exist or is revoked |
| `ADMIN_USER_ALREADY_EXISTS` | 409 | Email already registered |
| `ADMIN_MEMBER_ALREADY_EXISTS` | 409 | User is already in the team |
| `ADMIN_TEAM_NOT_FOUND` | 404 | Team ID does not exist |
