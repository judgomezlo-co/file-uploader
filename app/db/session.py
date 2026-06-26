import os
import ssl
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


def _build_engine():
    connect_args: dict = {}

    if settings.DB_USE_SSL:
        # Verify RDS server certificate — prevents MITM on the public endpoint
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.verify_mode = ssl.CERT_REQUIRED
        ssl_ctx.load_verify_locations(settings.DB_SSL_CERT_PATH)
        connect_args["ssl"] = ssl_ctx

    # Lambda: each invocation may land on a different container instance.
    # A standard connection pool would leave idle connections open, exhausting
    # RDS max_connections quickly under concurrent Lambda invocations.
    # NullPool opens and closes one connection per request — no leaked sockets.
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        return create_async_engine(
            settings.DATABASE_URL,
            poolclass=NullPool,
            connect_args=connect_args,
        )

    # Local / ECS: persistent pool with health-check ping
    return create_async_engine(
        settings.DATABASE_URL,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_recycle=settings.DB_POOL_RECYCLE,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


engine = _build_engine()
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
