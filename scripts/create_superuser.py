#!/usr/bin/env python3
"""
Crea el superusuario inicial en producción si no existe.

Uso:
    SUPERUSER_EMAIL=admin@example.com SUPERUSER_PASSWORD=secret python scripts/create_superuser.py

Variables de entorno requeridas:
    SUPERUSER_EMAIL       — email del superusuario a crear
    SUPERUSER_PASSWORD    — contraseña en texto plano (se hashea con bcrypt antes de guardar)
    DATABASE_URL          — URL de conexión a PostgreSQL, o se carga desde Secrets Manager
    USE_SECRETS_MANAGER   — "true" para cargar DATABASE_URL desde AWS Secrets Manager
    SECRETS_MANAGER_SECRET_ID — nombre/ARN del secret en Secrets Manager
"""
import asyncio
import json
import os
import uuid

import asyncpg
import bcrypt
import boto3


def _load_secrets() -> None:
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


async def main() -> None:
    _load_secrets()

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL no está definida (ni en env ni en Secrets Manager)")

    email = os.environ.get("SUPERUSER_EMAIL")
    password = os.environ.get("SUPERUSER_PASSWORD")
    if not email or not password:
        raise RuntimeError("SUPERUSER_EMAIL y SUPERUSER_PASSWORD son requeridos")

    # asyncpg usa postgresql://, no postgresql+asyncpg://
    dsn = database_url.replace("postgresql+asyncpg://", "postgresql://")
    use_ssl = os.environ.get("DB_USE_SSL", "false").lower() == "true"

    conn = await asyncpg.connect(dsn, ssl="require" if use_ssl else None)
    try:
        existing = await conn.fetchrow("SELECT id FROM users WHERE email = $1", email)
        if existing:
            print(f"El usuario {email!r} ya existe — no se modifica.")
            return

        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        user_id = str(uuid.uuid4())

        await conn.execute(
            """
            INSERT INTO users (id, email, hashed_password, is_active, is_superuser, created_at, updated_at)
            VALUES ($1::uuid, $2, $3, true, true, NOW(), NOW())
            """,
            user_id,
            email,
            hashed,
        )
        print("=== Superusuario creado ===")
        print(f"  Email:    {email}")
        print(f"  Password: {password}")
        print(f"  ID:       {user_id}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
