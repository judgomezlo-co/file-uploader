import hmac
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings

# Hardcoded — never configurable to prevent algorithm-confusion attacks
_JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def create_access_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRATION_MINUTES)
    return jwt.encode(
        {"sub": user_id, "exp": expire},
        settings.JWT_SECRET,
        algorithm=_JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> str | None:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[_JWT_ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None


def generate_api_key() -> tuple[str, str, str]:
    """Return (raw_key, prefix, hashed_key). raw_key is shown once on creation only."""
    raw_key = f"fup_{secrets.token_urlsafe(32)}"
    prefix = raw_key[:12]
    hashed = hash_api_key(raw_key)
    return raw_key, prefix, hashed


def hash_api_key(raw_key: str) -> str:
    """HMAC-SHA256 keyed with API_KEY_HMAC_SECRET — offline verification requires the server secret."""
    return hmac.new(
        settings.API_KEY_HMAC_SECRET.encode(),
        raw_key.encode(),
        "sha256",
    ).hexdigest()
