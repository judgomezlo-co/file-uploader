from datetime import UTC, datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list[dict[str, Any]] | None = None


class ResponseMeta(BaseModel):
    request_id: str
    timestamp: datetime
    api_version: str = "v1"


class BaseResponse(BaseModel, Generic[T]):
    success: bool
    data: T | None = None
    error: ErrorDetail | None = None
    meta: ResponseMeta

    @classmethod
    def ok(cls, data: T, request_id: str) -> "BaseResponse[T]":
        return cls(
            success=True,
            data=data,
            error=None,
            meta=ResponseMeta(
                request_id=request_id,
                timestamp=datetime.now(UTC),
            ),
        )

    @classmethod
    def fail(
        cls, code: str, message: str, request_id: str, details: list | None = None
    ) -> "BaseResponse[None]":
        return cls(
            success=False,
            data=None,
            error=ErrorDetail(code=code, message=message, details=details),
            meta=ResponseMeta(
                request_id=request_id,
                timestamp=datetime.now(UTC),
            ),
        )


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int
    has_next: bool
    has_previous: bool


class PaginatedResponse(BaseModel, Generic[T]):
    success: bool
    data: list[T]
    pagination: PaginationMeta
    error: ErrorDetail | None = None
    meta: ResponseMeta
