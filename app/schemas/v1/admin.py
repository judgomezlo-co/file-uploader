import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

Scope = Literal[
    "uploads:write",
    "uploads:read",
    "admin:schemas:write",
    "admin:schemas:read",
    "admin:keys:manage",
    "admin:users:manage",
]

_SLUG_PATTERN = r"^[a-zA-Z0-9_\-]+$"


# --- Validation Schemas ---

class ColumnDefinition(BaseModel):
    name: str
    dtype: Literal["string", "integer", "float", "date", "boolean"]
    nullable: bool = True
    null_threshold: float = Field(default=100.0, ge=0.0, le=100.0)


class CreateSchemaRequest(BaseModel):
    project_type: str = Field(min_length=1, max_length=100, pattern=_SLUG_PATTERN)
    file_type: str = Field(min_length=1, max_length=50, pattern=_SLUG_PATTERN)
    columns: list[ColumnDefinition]


class SchemaOut(BaseModel):
    id: uuid.UUID
    project_type: str
    file_type: str
    columns: list[ColumnDefinition]
    version: int
    created_by_email: str
    created_at: datetime
    updated_at: datetime


# --- API Keys ---

class CreateKeyRequest(BaseModel):
    name: str
    scopes: list[Scope]
    owner_id: uuid.UUID
    expires_at: datetime | None = None


class ApiKeyOut(BaseModel):
    id: uuid.UUID
    name: str
    key_prefix: str
    scopes: list[str]
    owner_id: uuid.UUID
    created_by_id: uuid.UUID
    expires_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime


class ApiKeyCreated(ApiKeyOut):
    raw_key: str  # Returned only on creation — never stored


# --- Users ---

class CreateUserRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    is_active: bool = True
    is_superuser: bool = False


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    is_active: bool
    is_superuser: bool = False
    created_at: datetime


# --- Teams ---

class CreateTeamRequest(BaseModel):
    name: str


class TeamOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime


class AddMemberRequest(BaseModel):
    user_id: uuid.UUID
    role: Literal["MEMBER", "LEAD"] = "MEMBER"
