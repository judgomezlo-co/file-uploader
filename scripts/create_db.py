"""Crea la base de datos de la aplicación si no existe."""
import asyncio
import json
import os

import asyncpg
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

    database_url = os.environ.get("DATABASE_URL", "")
    dsn = database_url.replace("postgresql+asyncpg://", "postgresql://")

    # Extraer el nombre de la BD de la URL y conectarse a 'postgres' para crearla
    last_slash = dsn.rfind("/")
    db_name = dsn[last_slash + 1:]
    postgres_dsn = dsn[:last_slash] + "/postgres"

    use_ssl = os.environ.get("DB_USE_SSL", "false").lower() == "true"
    conn = await asyncpg.connect(postgres_dsn, ssl="require" if use_ssl else None)
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", db_name
        )
        if exists:
            print(f"Base de datos '{db_name}' ya existe.")
            return
        # CREATE DATABASE no puede correr dentro de una transacción
        await conn.execute(f'CREATE DATABASE "{db_name}"')
        print(f"Base de datos '{db_name}' creada exitosamente.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
