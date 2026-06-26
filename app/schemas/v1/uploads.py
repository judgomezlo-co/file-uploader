import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.upload_log import UploadStatus


class SheetInfo(BaseModel):
    sheet_name_requested: str | None
    sheet_name_used: str | None
    fuzzy_matched: bool
    fuzzy_score: float | None


class ValidationResult(BaseModel):
    passed: bool
    errors: list[dict]
    warnings: list[dict]
    row_count: int
    null_summary: dict[str, float]


class UploadOut(BaseModel):
    upload_id: uuid.UUID
    status: UploadStatus
    original_filename: str
    s3_path: str
    project_type: str
    file_type: str
    sheet_info: SheetInfo | None
    validation_result: ValidationResult | None
    uploaded_at: datetime


class UploadListItem(BaseModel):
    upload_id: uuid.UUID
    status: UploadStatus
    original_filename: str
    project_type: str
    file_type: str
    uploaded_at: datetime
