import re
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import func as sqlfunc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import require_scope
from app.core.exceptions import FileTooLargeError
from app.db.session import get_db
from app.models.api_key import ApiKey
from app.models.upload_log import UploadLog, UploadStatus
from app.models.user import User
from app.models.validation_schema import ValidationSchema
from app.schemas.base import (
    BaseResponse,
    PaginatedResponse,
    PaginationMeta,
    ResponseMeta,
)
from app.schemas.v1.uploads import (
    SheetInfo,
    UploadListItem,
    UploadOut,
    ValidationResult,
)
from app.services import s3, sheets, validation

_META = {"request_id": "uuid", "timestamp": "2026-06-24T10:00:00Z", "api_version": "v1"}
_SLUG_PATTERN = re.compile(r"^[a-zA-Z0-9_\-]+$")

router = APIRouter(prefix="/uploads", tags=["Archivos"])


def _validate_slug(value: str, field: str) -> str:
    """Reject values with characters outside the allowed slug character set."""
    if not value or not _SLUG_PATTERN.match(value):
        from fastapi import HTTPException
        raise HTTPException(
            status_code=422,
            detail={
                "code": "UPLOAD_INVALID_FIELD",
                "message": f"'{field}' must contain only letters, numbers, dashes and underscores.",
            },
        )
    return value


@router.post(
    "",
    response_model=BaseResponse[UploadOut],
    summary="Subir archivo",
    responses={
        200: {
            "description": (
                "Archivo recibido. Revisa `data.status`: `VALIDATED` = pasó validación, "
                "`FAILED` = falló pero el archivo **sí se guardó** en S3."
            ),
            "content": {
                "application/json": {
                    "examples": {
                        "validado": {
                            "summary": "CSV válido",
                            "value": {
                                "success": True,
                                "data": {
                                    "upload_id": "95ca2217-1865-4397-a694-2f7347a3daab",
                                    "status": "VALIDATED",
                                    "original_filename": "reporte_junio.csv",
                                    "s3_path": "s3://bucket/credito/reporte_mensual/2026/06/uuid_reporte_junio.csv",
                                    "project_type": "credito",
                                    "file_type": "reporte_mensual",
                                    "sheet_info": None,
                                    "validation_result": {
                                        "passed": True,
                                        "errors": [],
                                        "warnings": [],
                                        "row_count": 500,
                                        "null_summary": {"cliente_id": 0.0, "monto": 2.0, "fecha": 0.0},
                                    },
                                    "uploaded_at": "2026-06-24T10:00:00Z",
                                },
                                "error": None,
                                "meta": _META,
                            },
                        },
                        "fallido": {
                            "summary": "CSV con errores de validación",
                            "value": {
                                "success": True,
                                "data": {
                                    "upload_id": "dab701f0-14b8-43e1-a43e-064d1bb266be",
                                    "status": "FAILED",
                                    "original_filename": "reporte_malo.csv",
                                    "s3_path": "s3://bucket/credito/reporte_mensual/2026/06/uuid_reporte_malo.csv",
                                    "project_type": "credito",
                                    "file_type": "reporte_mensual",
                                    "sheet_info": None,
                                    "validation_result": {
                                        "passed": False,
                                        "errors": [
                                            {
                                                "code": "VALIDATION_COLUMN_MISSING",
                                                "message": "Required columns are missing.",
                                                "details": {"missing": ["fecha"]},
                                            },
                                        ],
                                        "warnings": [],
                                        "row_count": 2,
                                        "null_summary": {"cliente_id": 0.0, "monto": 50.0},
                                    },
                                    "uploaded_at": "2026-06-24T10:00:00Z",
                                },
                                "error": None,
                                "meta": _META,
                            },
                        },
                        "xlsx_fuzzy": {
                            "summary": "XLSX con hoja resuelta por fuzzy matching",
                            "value": {
                                "success": True,
                                "data": {
                                    "upload_id": "uuid",
                                    "status": "VALIDATED",
                                    "original_filename": "informe.xlsx",
                                    "s3_path": "s3://bucket/...",
                                    "project_type": "credito",
                                    "file_type": "reporte_mensual",
                                    "sheet_info": {
                                        "sheet_name_requested": "eportecredito",
                                        "sheet_name_used": "reporteCredito",
                                        "fuzzy_matched": True,
                                        "fuzzy_score": 91.2,
                                    },
                                    "validation_result": {
                                        "passed": True,
                                        "errors": [],
                                        "warnings": [],
                                        "row_count": 200,
                                        "null_summary": {},
                                    },
                                    "uploaded_at": "2026-06-24T10:00:00Z",
                                },
                                "error": None,
                                "meta": _META,
                            },
                        },
                    }
                }
            },
        },
        401: {"description": "Sin autenticación"},
        403: {"description": "API key sin scope `uploads:write`"},
        413: {
            "description": "Archivo demasiado grande",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "data": None,
                        "error": {
                            "code": "UPLOAD_FILE_TOO_LARGE",
                            "message": "File exceeds the maximum allowed size of 50 MB.",
                            "details": None,
                        },
                        "meta": _META,
                    }
                }
            },
        },
        422: {
            "description": "Nombre de hoja no encontrado en el XLSX",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "data": None,
                        "error": {
                            "code": "UPLOAD_SHEET_NOT_FOUND",
                            "message": "Sheet 'hoja_x' not found and no close match above threshold.",
                            "details": [{"available_sheets": ["Sheet1", "reporteCredito"]}],
                        },
                        "meta": _META,
                    }
                }
            },
        },
    },
)
async def upload_file(
    request: Request,
    file: Annotated[UploadFile, File(description="Archivo a subir. Soporta CSV, XLSX, XLS y Parquet.")],
    project_type: Annotated[str, Form(description="Tipo de proyecto. Determina qué schema de validación se aplica.", examples=["credito"])],  # noqa: E501
    file_type: Annotated[str, Form(description="Tipo de archivo dentro del proyecto.", examples=["reporte_mensual"])],
    sheet_name: Annotated[str | None, Form(description="Solo XLSX: nombre de la hoja a leer. Si se omite, se usa la primera. Soporta fuzzy matching (umbral 85%).")] = None,  # noqa: E501
    auth=Depends(require_scope("uploads:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Sube un archivo al sistema.

    El archivo **siempre se guarda en S3** — independientemente de si pasa la validación.
    Esto garantiza trazabilidad completa.

    El resultado de validación está en `data.validation_result`:
    - `passed: true` → todas las columnas y umbrales de nulos OK
    - `passed: false` → revisar `errors[]` para ver qué falló
    - `warnings[]` → avisos no bloqueantes (ej: sin schema configurado para este tipo)

    Para archivos XLSX, si se manda `sheet_name` y no coincide exactamente,
    se intenta fuzzy matching. Si el score supera el 85%, se usa la hoja más cercana
    y `sheet_info.fuzzy_matched` queda en `true`.
    """
    user: User
    api_key: ApiKey | None
    user, api_key = auth

    _validate_slug(project_type, "project_type")
    _validate_slug(file_type, "file_type")

    # Stream file read: enforce size limit during read, not after full buffering
    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    chunks: list[bytes] = []
    size = 0
    async for chunk in file:
        size += len(chunk)
        if size > max_bytes:
            raise FileTooLargeError(settings.MAX_FILE_SIZE_MB)
        chunks.append(chunk)
    file_bytes = b"".join(chunks)

    filename = file.filename or "unknown"
    extension = filename.rsplit(".", 1)[-1] if "." in filename else ""
    upload_id = str(uuid.uuid4())

    sheet_info: SheetInfo | None = None
    sheet_name_used: str | None = None

    if extension.lower() in ("xlsx", "xls"):
        resolution = sheets.resolve_sheet(file_bytes, sheet_name)
        sheet_name_used = resolution.sheet_name_used
        sheet_info = SheetInfo(
            sheet_name_requested=sheet_name,
            sheet_name_used=resolution.sheet_name_used,
            fuzzy_matched=resolution.fuzzy_matched,
            fuzzy_score=resolution.fuzzy_score,
        )

    s3_key = s3.build_s3_key(project_type, file_type, upload_id, filename)
    s3_path = s3.upload_bytes(
        file_bytes, s3_key, file.content_type or "application/octet-stream"
    )

    schema_result = await db.execute(
        select(ValidationSchema)
        .where(
            ValidationSchema.project_type == project_type,
            ValidationSchema.file_type == file_type,
            ValidationSchema.deleted_at.is_(None),
        )
        .order_by(ValidationSchema.version.desc())
        .limit(1)
    )
    schema = schema_result.scalar_one_or_none()

    val_result = validation.validate(file_bytes, extension, sheet_name_used, schema)
    upload_status = UploadStatus.VALIDATED if val_result["passed"] else UploadStatus.FAILED

    log = UploadLog(
        id=uuid.UUID(upload_id),
        original_filename=filename,
        s3_path=s3_path,
        project_type=project_type,
        file_type=file_type,
        sheet_name_requested=sheet_name,
        sheet_name_used=sheet_name_used,
        fuzzy_matched=sheet_info.fuzzy_matched if sheet_info else False,
        fuzzy_score=sheet_info.fuzzy_score if sheet_info else None,
        status=upload_status,
        validation_result=val_result,
        uploaded_by_id=user.id,
        api_key_id=api_key.id if api_key else None,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    return BaseResponse.ok(
        UploadOut(
            upload_id=log.id,
            status=log.status,
            original_filename=log.original_filename,
            s3_path=log.s3_path,
            project_type=log.project_type,
            file_type=log.file_type,
            sheet_info=sheet_info,
            validation_result=ValidationResult(**val_result),
            uploaded_at=log.created_at,
        ),
        request_id=str(request.state.request_id),
    )


@router.get(
    "",
    response_model=PaginatedResponse[UploadListItem],
    summary="Historial de uploads",
    responses={
        200: {
            "description": "Lista paginada de uploads del usuario autenticado",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": [
                            {
                                "upload_id": "95ca2217-1865-4397-a694-2f7347a3daab",
                                "status": "VALIDATED",
                                "original_filename": "reporte_junio.csv",
                                "project_type": "credito",
                                "file_type": "reporte_mensual",
                                "uploaded_at": "2026-06-24T10:00:00Z",
                            }
                        ],
                        "pagination": {
                            "page": 1,
                            "page_size": 20,
                            "total_items": 1,
                            "total_pages": 1,
                            "has_next": False,
                            "has_previous": False,
                        },
                        "error": None,
                        "meta": _META,
                    }
                }
            },
        },
        401: {"description": "Sin autenticación"},
        403: {"description": "API key sin scope `uploads:read`"},
    },
)
async def list_uploads(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth=Depends(require_scope("uploads:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Lista los uploads del usuario autenticado, ordenados por fecha descendente.

    Usa `page` y `page_size` para paginar. Revisa `pagination.has_next` para saber si hay más páginas.
    """
    user, _ = auth

    total = (
        await db.execute(
            select(sqlfunc.count()).where(
                UploadLog.uploaded_by_id == user.id, UploadLog.deleted_at.is_(None)
            )
        )
    ).scalar_one()

    result = await db.execute(
        select(UploadLog)
        .where(UploadLog.uploaded_by_id == user.id, UploadLog.deleted_at.is_(None))
        .order_by(UploadLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    logs = result.scalars().all()

    return PaginatedResponse(
        success=True,
        data=[
            UploadListItem(
                upload_id=log.id,
                status=log.status,
                original_filename=log.original_filename,
                project_type=log.project_type,
                file_type=log.file_type,
                uploaded_at=log.created_at,
            )
            for log in logs
        ],
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=max(1, (total + page_size - 1) // page_size),
            has_next=page * page_size < total,
            has_previous=page > 1,
        ),
        meta=ResponseMeta(
            request_id=str(request.state.request_id),
            timestamp=datetime.now(UTC),
        ),
    )
