# Data Models

All UUIDs are v4. All timestamps are ISO 8601 UTC.

---

## UploadOut

Returned by `POST /api/v1/uploads`.

```json
{
  "upload_id": "uuid",
  "status": "VALIDATED | FAILED",
  "original_filename": "report.xlsx",
  "s3_path": "s3://bucket/project_x/report/2026/06/uuid_report.xlsx",
  "project_type": "project_x",
  "file_type": "report",
  "sheet_info": {
    "sheet_name_requested": "eportecredito",
    "sheet_name_used": "reporteCredito",
    "fuzzy_matched": true,
    "fuzzy_score": 91.2
  },
  "validation_result": {
    "passed": false,
    "errors": [
      {
        "code": "VALIDATION_COLUMN_MISSING",
        "message": "Required columns are missing.",
        "details": { "missing": ["col_3"] }
      }
    ],
    "warnings": [],
    "row_count": 1500,
    "null_summary": { "col_1": 0.0, "col_2": 5.3 }
  },
  "uploaded_at": "2026-06-24T10:00:00Z"
}
```

`sheet_info` is `null` for non-Excel files.

---

## ColumnDefinition

Used when creating a validation schema.

```json
{
  "name": "customer_id",
  "dtype": "string | integer | float | date | boolean",
  "nullable": true,
  "null_threshold": 10.0
}
```

`null_threshold` is the maximum percentage of null values allowed (0–100). Exceeding it produces `VALIDATION_NULL_THRESHOLD_EXCEEDED`.

---

## ApiKeyCreated

Returned once on `POST /api/v1/admin/keys`. `raw_key` is never retrievable again.

```json
{
  "id": "uuid",
  "name": "agent-production",
  "key_prefix": "fup_AbCdEf",
  "scopes": ["uploads:write", "uploads:read"],
  "owner_id": "uuid",
  "created_by_id": "uuid",
  "expires_at": null,
  "last_used_at": null,
  "created_at": "2026-06-24T10:00:00Z",
  "raw_key": "fup_<full_key>"
}
```

---

## SchemaOut

```json
{
  "id": "uuid",
  "project_type": "project_x",
  "file_type": "report",
  "columns": [
    { "name": "col_1", "dtype": "string", "nullable": false, "null_threshold": 0.0 },
    { "name": "col_2", "dtype": "integer", "nullable": true, "null_threshold": 20.0 }
  ],
  "version": 2,
  "created_by_email": "admin@example.com",
  "created_at": "2026-06-24T10:00:00Z",
  "updated_at": "2026-06-24T10:00:00Z"
}
```

Schema versions increment automatically. The latest active version is always used for validation.
