import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: list | None = None,
    ):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


class SheetNotFoundError(AppError):
    def __init__(self, requested: str, available: list[str]):
        super().__init__(
            code="UPLOAD_SHEET_NOT_FOUND",
            message=f"Sheet '{requested}' not found and no close match above threshold.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=[{"available_sheets": available}],
        )


class FileTooLargeError(AppError):
    def __init__(self, max_mb: int):
        super().__init__(
            code="UPLOAD_FILE_TOO_LARGE",
            message=f"File exceeds the maximum allowed size of {max_mb} MB.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )


def _build_error_body(request: Request, code: str, message: str, details) -> dict:
    request_id = str(getattr(request.state, "request_id", uuid.uuid4()))
    return {
        "success": False,
        "data": None,
        "error": {"code": code, "message": message, "details": details},
        "meta": {
            "request_id": request_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "api_version": "v1",
        },
    }


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_build_error_body(request, exc.code, exc.message, exc.details),
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        code = detail["code"]
        message = detail.get("message", str(detail))
        details = detail.get("details")
    else:
        code = f"HTTP_{exc.status_code}"
        message = str(detail)
        details = None
    return JSONResponse(
        status_code=exc.status_code,
        content=_build_error_body(request, code, message, details),
    )


async def validation_error_handler(request: Request, exc) -> JSONResponse:
    errors = [
        {"field": ".".join(str(loc) for loc in e["loc"]), "message": e["msg"]}
        for e in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=_build_error_body(request, "VALIDATION_ERROR", "Request validation failed.", errors),
    )
