import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func as sqlfunc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_scope
from app.db.session import get_db
from app.models.validation_schema import ValidationSchema
from app.schemas.base import (
    BaseResponse,
    PaginatedResponse,
    PaginationMeta,
    ResponseMeta,
)
from app.schemas.v1.admin import CreateSchemaRequest, SchemaOut

_META = {"request_id": "uuid", "timestamp": "2026-06-24T10:00:00Z", "api_version": "v1"}

_SCHEMA_EXAMPLE = {
    "id": "502b85ec-39f3-4ca1-a099-e691c69ab7e4",
    "project_type": "credito",
    "file_type": "reporte_mensual",
    "columns": [
        {"name": "cliente_id", "dtype": "string", "nullable": False, "null_threshold": 0.0},
        {"name": "monto", "dtype": "float", "nullable": False, "null_threshold": 5.0},
        {"name": "fecha", "dtype": "date", "nullable": False, "null_threshold": 0.0},
    ],
    "version": 1,
    "created_by_email": "admin@example.com",
    "created_at": "2026-06-24T10:00:00Z",
    "updated_at": "2026-06-24T10:00:00Z",
}

router = APIRouter(prefix="/schemas", tags=["Esquemas de Validación"])


@router.post(
    "",
    response_model=BaseResponse[SchemaOut],
    summary="Crear esquema de validación",
    responses={
        200: {
            "description": "Esquema creado. Si ya existía uno para esa combinación, se crea una nueva versión.",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": _SCHEMA_EXAMPLE,
                        "error": None,
                        "meta": _META,
                    }
                }
            },
        },
        401: {"description": "Sin autenticación"},
        403: {"description": "API key sin scope `admin:schemas:write`"},
    },
)
async def create_schema(
    body: CreateSchemaRequest,
    request: Request,
    auth=Depends(require_scope("admin:schemas:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Crea o versiona un esquema de validación para una combinación `project_type + file_type`.

    Si ya existe un esquema activo para esa combinación, se crea una versión nueva
    (la más reciente es la que se aplica en los uploads). Las versiones anteriores quedan
    en historial pero no se eliminan.

    **Campos de columna:**
    - `name`: nombre exacto de la columna en el archivo
    - `dtype`: tipo esperado (`string`, `integer`, `float`, `date`, `boolean`)
    - `nullable`: si la columna puede tener nulos
    - `null_threshold`: porcentaje máximo de nulos permitido (0–100)
    """
    user, _ = auth

    latest_result = await db.execute(
        select(ValidationSchema)
        .where(
            ValidationSchema.project_type == body.project_type,
            ValidationSchema.file_type == body.file_type,
            ValidationSchema.deleted_at.is_(None),
        )
        .order_by(ValidationSchema.version.desc())
        .limit(1)
    )
    existing = latest_result.scalar_one_or_none()
    next_version = (existing.version + 1) if existing else 1

    schema = ValidationSchema(
        project_type=body.project_type,
        file_type=body.file_type,
        columns=[c.model_dump() for c in body.columns],
        version=next_version,
        created_by_id=user.id,
    )
    db.add(schema)
    await db.commit()
    await db.refresh(schema)
    await db.refresh(schema, ["created_by"])

    return BaseResponse.ok(
        SchemaOut(
            id=schema.id,
            project_type=schema.project_type,
            file_type=schema.file_type,
            columns=body.columns,
            version=schema.version,
            created_by_email=schema.created_by.email,
            created_at=schema.created_at,
            updated_at=schema.updated_at,
        ),
        request_id=str(request.state.request_id),
    )


@router.get(
    "",
    response_model=PaginatedResponse[SchemaOut],
    summary="Listar esquemas",
    responses={
        200: {
            "description": "Lista paginada de todos los esquemas activos",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": [_SCHEMA_EXAMPLE],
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
        403: {"description": "API key sin scope `admin:schemas:read`"},
    },
)
async def list_schemas(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth=Depends(require_scope("admin:schemas:read")),
    db: AsyncSession = Depends(get_db),
):
    """Lista todos los esquemas activos (no eliminados), ordenados por fecha de creación descendente."""
    total = (
        await db.execute(
            select(sqlfunc.count()).where(ValidationSchema.deleted_at.is_(None))
        )
    ).scalar_one()

    result = await db.execute(
        select(ValidationSchema)
        .where(ValidationSchema.deleted_at.is_(None))
        .order_by(ValidationSchema.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    schemas = result.scalars().all()

    items: list[SchemaOut] = []
    for s in schemas:
        await db.refresh(s, ["created_by"])
        items.append(
            SchemaOut(
                id=s.id,
                project_type=s.project_type,
                file_type=s.file_type,
                columns=s.columns,
                version=s.version,
                created_by_email=s.created_by.email,
                created_at=s.created_at,
                updated_at=s.updated_at,
            )
        )

    return PaginatedResponse(
        success=True,
        data=items,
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


@router.delete(
    "/{schema_id}",
    response_model=BaseResponse[None],
    summary="Eliminar esquema",
    responses={
        200: {
            "description": "Esquema marcado como eliminado (soft delete). Los uploads existentes no se ven afectados.",
            "content": {
                "application/json": {
                    "example": {"success": True, "data": None, "error": None, "meta": _META}
                }
            },
        },
        401: {"description": "Sin autenticación"},
        403: {"description": "API key sin scope `admin:schemas:write`"},
        404: {
            "description": "Esquema no encontrado",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "data": None,
                        "error": {
                            "code": "ADMIN_SCHEMA_NOT_FOUND",
                            "message": "Schema not found.",
                            "details": None,
                        },
                        "meta": _META,
                    }
                }
            },
        },
    },
)
async def delete_schema(
    schema_id: uuid.UUID,
    request: Request,
    auth=Depends(require_scope("admin:schemas:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Soft-delete de un esquema. El registro queda en la base de datos con `deleted_at` seteado.

    Los uploads realizados con este esquema conservan su `validation_result` intacto.
    Los nuevos uploads para esa combinación quedarán sin schema (recibirán una advertencia en `warnings[]`).
    """
    schema = await db.get(ValidationSchema, schema_id)
    if not schema or schema.deleted_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "ADMIN_SCHEMA_NOT_FOUND", "message": "Schema not found."},
        )

    schema.deleted_at = datetime.now(UTC)
    await db.commit()
    return BaseResponse.ok(None, request_id=str(request.state.request_id))
