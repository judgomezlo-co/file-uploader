import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token, hash_api_key
from app.db.session import get_db
from app.models.api_key import ApiKey
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail={"code": "AUTH_INVALID_CREDENTIALS", "message": "Invalid or missing credentials."},
)

_FORBIDDEN = HTTPException(
    status_code=status.HTTP_403_FORBIDDEN,
    detail={
        "code": "AUTH_INSUFFICIENT_PERMISSIONS",
        "message": "You do not have permission to perform this action.",
    },
)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    raw_api_key: Annotated[str | None, Depends(api_key_header)],
    db: AsyncSession = Depends(get_db),
) -> tuple[User, ApiKey | None]:
    if credentials:
        user_id = decode_access_token(credentials.credentials)
        if not user_id:
            raise _UNAUTHORIZED
        user = await db.get(User, uuid.UUID(user_id))
        if not user or not user.is_active or user.deleted_at is not None:
            raise _UNAUTHORIZED
        return user, None

    if raw_api_key:
        hashed = hash_api_key(raw_api_key)
        result = await db.execute(
            select(ApiKey).where(ApiKey.hashed_key == hashed, ApiKey.deleted_at.is_(None))
        )
        api_key = result.scalar_one_or_none()
        if not api_key:
            raise _UNAUTHORIZED

        # Enforce expiry
        if api_key.expires_at and api_key.expires_at < datetime.now(timezone.utc):
            raise _UNAUTHORIZED

        user = await db.get(User, api_key.owner_id)
        if not user or not user.is_active or user.deleted_at is not None:
            raise _UNAUTHORIZED

        # Record usage (best-effort — we commit immediately so it's not rolled back with the request)
        api_key.last_used_at = datetime.now(timezone.utc)
        await db.commit()

        return user, api_key

    raise _UNAUTHORIZED


def require_scope(*scopes: str):
    async def dependency(
        auth: tuple[User, ApiKey | None] = Depends(get_current_user),
    ) -> tuple[User, ApiKey | None]:
        user, api_key = auth

        if api_key is not None:
            # API key path: enforce declared scopes
            missing = [s for s in scopes if s not in api_key.scopes]
            if missing:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "AUTH_INSUFFICIENT_PERMISSIONS",
                        "message": f"API key is missing required scopes: {missing}",
                    },
                )
        else:
            # JWT path: only superusers can reach scoped (admin) endpoints
            if not user.is_superuser:
                raise _FORBIDDEN

        return auth

    return dependency
