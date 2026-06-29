import json
import os
from functools import lru_cache
from typing import Literal

import boto3
from pydantic_settings import BaseSettings, SettingsConfigDict


def _inject_secrets_into_env() -> None:
    """Load Secrets Manager secret into env vars before Settings is instantiated."""
    if os.environ.get("USE_SECRETS_MANAGER", "").lower() != "true":
        return
    secret_id = os.environ.get("SECRETS_MANAGER_SECRET_ID")
    if not secret_id:
        return
    region = os.environ.get("AWS_REGION", "us-east-1")
    client = boto3.client("secretsmanager", region_name=region)
    response = client.get_secret_value(SecretId=secret_id)
    for key, value in json.loads(response["SecretString"]).items():
        os.environ.setdefault(key, str(value))


_inject_secrets_into_env()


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

    DB_USE_SSL: bool = False
    DB_SSL_CERT_PATH: str = "/var/task/rds-ca-bundle.pem"

    USE_SECRETS_MANAGER: bool = False
    SECRETS_MANAGER_SECRET_ID: str | None = None

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
