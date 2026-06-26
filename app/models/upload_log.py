import enum
import uuid

from sqlalchemy import JSON, Boolean, Float, ForeignKey, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import AuditMixin, Base


class UploadStatus(str, enum.Enum):
    ACCEPTED = "ACCEPTED"
    VALIDATED = "VALIDATED"
    FAILED = "FAILED"


class UploadLog(Base, AuditMixin):
    __tablename__ = "upload_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    s3_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    project_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_type: Mapped[str] = mapped_column(String(50), nullable=False)
    sheet_name_requested: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sheet_name_used: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fuzzy_matched: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fuzzy_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[UploadStatus] = mapped_column(SAEnum(UploadStatus), nullable=False)
    validation_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    api_key_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("api_keys.id"), nullable=True)

    uploaded_by: Mapped["User"] = relationship()
    api_key: Mapped["ApiKey | None"] = relationship()
