import json
from functools import lru_cache
from typing import Literal

import boto3
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_ENV: Literal["local", "production"] = "local"
    APP_NAME: str = "file_uploader"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_RECYCLE: int = 1800

    JWT_SECRET: str
    JWT_EXPIRATION_MINUTES: int = 60

    API_KEY_HMAC_SECRET: str

    AWS_BUCKET_NAME: str
    AWS_REGION: str = "us-east-1"
    AWS_ENDPOINT_URL: str | None = None
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None

    MAX_FILE_SIZE_MB: int = 50
    MAX_ROWS_PER_FILE: int = 500_000

    # SSL — always True in production (Lambda → RDS public endpoint)
    DB_USE_SSL: bool = False
    DB_SSL_CERT_PATH: str = "/var/task/rds-ca-bundle.pem"

    USE_SECRETS_MANAGER: bool = False
    SECRETS_MANAGER_SECRET_ID: str | None = None

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)


def _load_from_secrets_manager(settings: Settings) -> Settings:
    client = boto3.client("secretsmanager", region_name=settings.AWS_REGION)
    response = client.get_secret_value(SecretId=settings.SECRETS_MANAGER_SECRET_ID)
    secrets = json.loads(response["SecretString"])
    for key, value in secrets.items():
        if hasattr(settings, key):
            object.__setattr__(settings, key, value)
    return settings


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.USE_SECRETS_MANAGER and s.SECRETS_MANAGER_SECRET_ID:
        s = _load_from_secrets_manager(s)
    return s


settings = get_settings()
