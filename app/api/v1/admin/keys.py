import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_scope
from app.core.security import generate_api_key
from app.db.session import get_db
from app.models.api_key import ApiKey
from app.models.user import User
from app.schemas.base import BaseResponse
from app.schemas.v1.admin import ApiKeyCreated, CreateKeyRequest

_META = {"request_id": "uuid", "timestamp": "2026-06-24T10:00:00Z", "api_version": "v1"}

_KEY_CREATED_EXAMPLE = {
    "id": "3b812f70-2a43-4df9-82a7-0c3c5b7a9d11",
    "name": "Agente de carga mensual",
    "key_prefix": "fup_live_1a2b",
    "scopes": ["uploads:write", "uploads:read"],
    "owner_id": "16e89907-baa7-4c24-850f-4a27459d003e",
    "created_by_id": "16e89907-baa7-4c24-850f-4a27459d003e",
    "expires_at": None,
    "last_used_at": None,
    "created_at": "2026-06-24T10:00:00Z",
    "raw_key": "fup_live_1a2b3c4d5e6f7g8h9i0j_XXXXXXXXXXXXXXXX",
}

router = APIRouter(prefix="/keys", tags=["API Keys"])


@router.post(
    "",
    response_model=BaseResponse[ApiKeyCreated],
    summary="Crear API key",
    responses={
        200: {
            "description": (
                "API key creada. El campo `raw_key` **solo aparece aquí** — "
                "guárdalo de inmediato, no se puede recuperar después."
            ),
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": _KEY_CREATED_EXAMPLE,
                        "error": None,
                        "meta": _META,
                    }
                }
            },
        },
        401: {"description": "Sin autenticación"},
        403: {"description": "API key sin scope `admin:keys:manage`"},
    },
)
async def create_key(
    body: CreateKeyRequest,
    request: Request,
    auth=Depends(require_scope("admin:keys:manage")),
    db: AsyncSession = Depends(get_db),
):
    """
    Genera una nueva API key con los scopes especificados.

    **Importante:** `raw_key` se retorna **una sola vez** en esta respuesta.
    El sistema almacena únicamente el hash — si pierdes la key, debes revocarla y crear una nueva.

    **Scopes disponibles:**
    - `uploads:write` — subir archivos
    - `uploads:read` — listar historial de uploads
    - `admin:schemas:write` / `admin:schemas:read` — gestionar esquemas de validación
    - `admin:keys:manage` — crear y revocar API keys
    - `admin:users:manage` — gestionar usuarios y equipos
    """
    user, _ = auth

    target_user = await db.get(User, body.owner_id)
    if not target_user or not target_user.is_active or target_user.deleted_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "ADMIN_USER_NOT_FOUND", "message": "Target user not found or inactive."},
        )

    raw_key, prefix, hashed = generate_api_key()

    key = ApiKey(
        name=body.name,
        key_prefix=prefix,
        hashed_key=hashed,
        scopes=list(body.scopes),
        owner_id=body.owner_id,
        created_by_id=user.id,
        expires_at=body.expires_at,
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)

    return BaseResponse.ok(
        ApiKeyCreated(
            id=key.id,
            name=key.name,
            key_prefix=key.key_prefix,
            scopes=key.scopes,
            owner_id=key.owner_id,
            created_by_id=key.created_by_id,
            expires_at=key.expires_at,
            last_used_at=key.last_used_at,
            created_at=key.created_at,
            raw_key=raw_key,
        ),
        request_id=str(request.state.request_id),
    )


@router.delete(
    "/{key_id}",
    response_model=BaseResponse[None],
    summary="Revocar API key",
    responses={
        200: {
            "description": "Key revocada. Cualquier request que la use recibirá 401 inmediatamente.",
            "content": {
                "application/json": {
                    "example": {"success": True, "data": None, "error": None, "meta": _META}
                }
            },
        },
        401: {"description": "Sin autenticación"},
        403: {"description": "API key sin scope `admin:keys:manage`"},
        404: {
            "description": "Key no encontrada o ya revocada",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "data": None,
                        "error": {
                            "code": "ADMIN_KEY_NOT_FOUND",
                            "message": "API key not found.",
                            "details": None,
                        },
                        "meta": _META,
                    }
                }
            },
        },
    },
)
async def revoke_key(
    key_id: uuid.UUID,
    request: Request,
    auth=Depends(require_scope("admin:keys:manage")),
    db: AsyncSession = Depends(get_db),
):
    """
    Revoca una API key por su ID. La revocación es inmediata (soft delete con `deleted_at`).

    Usa `key_prefix` para identificar visualmente la key sin exponer el secreto completo.
    """
    key = await db.get(ApiKey, key_id)
    if not key or key.deleted_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "ADMIN_KEY_NOT_FOUND", "message": "API key not found."},
        )

    key.deleted_at = datetime.now(timezone.utc)
    await db.commit()
    return BaseResponse.ok(None, request_id=str(request.state.request_id))
