import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_scope
from app.db.session import get_db
from app.models.team import Team
from app.models.user_team import TeamRole, UserTeam
from app.schemas.base import BaseResponse
from app.schemas.v1.admin import AddMemberRequest, CreateTeamRequest, TeamOut

_META = {"request_id": "uuid", "timestamp": "2026-06-24T10:00:00Z", "api_version": "v1"}

_TEAM_EXAMPLE = {
    "id": "c4a1b2e3-d5f6-7890-abcd-ef1234567890",
    "name": "Equipo Crédito",
    "created_at": "2026-06-24T10:00:00Z",
}

router = APIRouter(prefix="/teams", tags=["Equipos"])


@router.post(
    "",
    response_model=BaseResponse[TeamOut],
    summary="Crear equipo",
    responses={
        200: {
            "description": "Equipo creado",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "data": _TEAM_EXAMPLE,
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
async def create_team(
    body: CreateTeamRequest,
    request: Request,
    auth=Depends(require_scope("admin:users:manage")),
    db: AsyncSession = Depends(get_db),
):
    """
    Crea un equipo nuevo.

    Una vez creado, agrega miembros con `POST /admin/teams/{team_id}/members`.
    Un usuario puede pertenecer a múltiples equipos con roles distintos (`MEMBER` o `LEAD`).
    """
    team = Team(name=body.name)
    db.add(team)
    await db.commit()
    await db.refresh(team)

    return BaseResponse.ok(
        TeamOut(id=team.id, name=team.name, created_at=team.created_at),
        request_id=str(request.state.request_id),
    )


@router.post(
    "/{team_id}/members",
    response_model=BaseResponse[None],
    summary="Agregar miembro al equipo",
    responses={
        200: {
            "description": "Miembro agregado al equipo",
            "content": {
                "application/json": {
                    "example": {"success": True, "data": None, "error": None, "meta": _META}
                }
            },
        },
        401: {"description": "Sin autenticación"},
        403: {"description": "API key sin scope `admin:users:manage`"},
        404: {
            "description": "Equipo no encontrado",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "data": None,
                        "error": {
                            "code": "ADMIN_TEAM_NOT_FOUND",
                            "message": "Team not found.",
                            "details": None,
                        },
                        "meta": _META,
                    }
                }
            },
        },
        409: {
            "description": "El usuario ya es miembro de este equipo",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "data": None,
                        "error": {
                            "code": "ADMIN_MEMBER_ALREADY_EXISTS",
                            "message": "User is already a member of this team.",
                            "details": None,
                        },
                        "meta": _META,
                    }
                }
            },
        },
    },
)
async def add_member(
    team_id: uuid.UUID,
    body: AddMemberRequest,
    request: Request,
    auth=Depends(require_scope("admin:users:manage")),
    db: AsyncSession = Depends(get_db),
):
    """
    Agrega un usuario existente al equipo con el rol especificado.

    **Roles:**
    - `MEMBER` — acceso estándar al equipo
    - `LEAD` — líder del equipo (sin diferencia de permisos en la API actual, útil para auditoría)

    Si el usuario ya está en el equipo, retorna 409.
    """
    team = await db.get(Team, team_id)
    if not team or team.deleted_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "ADMIN_TEAM_NOT_FOUND", "message": "Team not found."},
        )

    existing = (
        await db.execute(
            select(UserTeam).where(
                UserTeam.user_id == body.user_id, UserTeam.team_id == team_id
            )
        )
    ).scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "ADMIN_MEMBER_ALREADY_EXISTS",
                "message": "User is already a member of this team.",
            },
        )

    membership = UserTeam(
        user_id=body.user_id,
        team_id=team_id,
        role=TeamRole[body.role],
    )
    db.add(membership)
    await db.commit()
    return BaseResponse.ok(None, request_id=str(request.state.request_id))
