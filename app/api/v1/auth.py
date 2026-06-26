from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models.team import Team
from app.models.user import User
from app.models.user_team import UserTeam
from app.schemas.base import BaseResponse
from app.schemas.v1.auth import LoginRequest, TeamOut, TokenResponse, UserOut

_META = {"request_id": "uuid", "timestamp": "2026-06-24T10:00:00Z", "api_version": "v1"}

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post(
    "/login",
    response_model=BaseResponse[TokenResponse],
    summary="Iniciar sesión",
    responses={
        200: {
            "description": "Login exitoso — retorna JWT",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": {
                            "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                            "token_type": "bearer",
                            "expires_in": 3600,
                        },
                        "error": None,
                        "meta": _META,
                    }
                }
            },
        },
        401: {
            "description": "Email o contraseña incorrectos",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "data": None,
                        "error": {
                            "code": "AUTH_INVALID_CREDENTIALS",
                            "message": "Invalid email or password.",
                            "details": None,
                        },
                        "meta": _META,
                    }
                }
            },
        },
    },
)
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Autentica con email y contraseña.

    Retorna un JWT válido por `expires_in` segundos.
    Úsalo en el header `Authorization: Bearer <access_token>`.
    """
    result = await db.execute(
        select(User).where(User.email == body.email, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()

    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_INVALID_CREDENTIALS",
                "message": "Invalid email or password.",
            },
        )

    token = create_access_token(str(user.id))
    return BaseResponse.ok(
        TokenResponse(
            access_token=token,
            expires_in=settings.JWT_EXPIRATION_MINUTES * 60,
        ),
        request_id=str(request.state.request_id),
    )


@router.get(
    "/me",
    response_model=BaseResponse[UserOut],
    summary="Usuario actual",
    responses={
        200: {
            "description": "Perfil del usuario autenticado con sus equipos",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": {
                            "id": "16e89907-baa7-4c24-850f-4a27459d003e",
                            "email": "admin@example.com",
                            "is_active": True,
                            "teams": [
                                {"id": "uuid", "name": "Equipo A", "role": "LEAD"}
                            ],
                            "created_at": "2026-06-24T10:00:00Z",
                        },
                        "error": None,
                        "meta": _META,
                    }
                }
            },
        },
        401: {"description": "Token inválido o expirado"},
    },
)
async def me(
    request: Request,
    auth=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna el perfil del usuario autenticado, incluyendo los equipos a los que pertenece y su rol en cada uno.
    """
    user, _ = auth

    memberships_result = await db.execute(
        select(UserTeam).where(UserTeam.user_id == user.id)
    )
    memberships = memberships_result.scalars().all()

    teams: list[TeamOut] = []
    for membership in memberships:
        team = await db.get(Team, membership.team_id)
        if team and team.deleted_at is None:
            teams.append(TeamOut(id=team.id, name=team.name, role=membership.role.value))

    return BaseResponse.ok(
        UserOut(
            id=user.id,
            email=user.email,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
            teams=teams,
            created_at=user.created_at,
        ),
        request_id=str(request.state.request_id),
    )
