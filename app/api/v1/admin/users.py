from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func as sqlfunc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_scope
from app.core.security import hash_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.base import (
    BaseResponse,
    PaginatedResponse,
    PaginationMeta,
    ResponseMeta,
)
from app.schemas.v1.admin import CreateUserRequest, UserOut

_META = {"request_id": "uuid", "timestamp": "2026-06-24T10:00:00Z", "api_version": "v1"}

_USER_EXAMPLE = {
    "id": "16e89907-baa7-4c24-850f-4a27459d003e",
    "email": "analista@empresa.com",
    "is_active": True,
    "created_at": "2026-06-24T10:00:00Z",
}

router = APIRouter(prefix="/users", tags=["Usuarios"])


@router.post(
    "",
    response_model=BaseResponse[UserOut],
    summary="Crear usuario",
    responses={
        200: {
            "description": "Usuario creado",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": _USER_EXAMPLE,
                        "error": None,
                        "meta": _META,
                    }
                }
            },
        },
        401: {"description": "Sin autenticación"},
        403: {"description": "API key sin scope `admin:users:manage`"},
        409: {
            "description": "Ya existe un usuario con ese email",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "data": None,
                        "error": {
                            "code": "ADMIN_USER_ALREADY_EXISTS",
                            "message": "A user with this email already exists.",
                            "details": None,
                        },
                        "meta": _META,
                    }
                }
            },
        },
    },
)
async def create_user(
    body: CreateUserRequest,
    request: Request,
    auth=Depends(require_scope("admin:users:manage")),
    db: AsyncSession = Depends(get_db),
):
    """
    Crea un nuevo usuario en el sistema.

    La contraseña se almacena hasheada (bcrypt). El usuario puede autenticarse con `/auth/login`
    para obtener un JWT, o usar una API key asociada a su cuenta.

    Para asignarlo a un equipo, usa `POST /admin/teams/{team_id}/members` después de crearlo.
    """
    existing = (
        await db.execute(select(User).where(User.email == body.email))
    ).scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "ADMIN_USER_ALREADY_EXISTS",
                "message": "A user with this email already exists.",
            },
        )

    user = User(
        email=body.email,
        hashed_password=hash_password(body.password),
        is_active=body.is_active,
        is_superuser=body.is_superuser,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return BaseResponse.ok(
        UserOut(
            id=user.id,
            email=user.email,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
            created_at=user.created_at,
        ),
        request_id=str(request.state.request_id),
    )


@router.get(
    "",
    response_model=PaginatedResponse[UserOut],
    summary="Listar usuarios",
    responses={
        200: {
            "description": "Lista paginada de usuarios activos",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": [_USER_EXAMPLE],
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
        403: {"description": "API key sin scope `admin:users:manage`"},
    },
)
async def list_users(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth=Depends(require_scope("admin:users:manage")),
    db: AsyncSession = Depends(get_db),
):
    """Lista todos los usuarios no eliminados, ordenados por fecha de creación descendente."""
    total = (
        await db.execute(select(sqlfunc.count()).where(User.deleted_at.is_(None)))
    ).scalar_one()

    result = await db.execute(
        select(User)
        .where(User.deleted_at.is_(None))
        .order_by(User.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    users = result.scalars().all()

    return PaginatedResponse(
        success=True,
        data=[
            UserOut(id=u.id, email=u.email, is_active=u.is_active, is_superuser=u.is_superuser, created_at=u.created_at)
            for u in users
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
