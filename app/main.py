import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

from app.api.v1.router import router as v1_router
from app.core.config import settings
from app.core.exceptions import (
    AppError,
    app_error_handler,
    http_exception_handler,
    validation_error_handler,
)

OPENAPI_TAGS = [
    {
        "name": "Autenticación",
        "description": (
            "Login con email/password y consulta del usuario actual. "
            "El token JWT retornado se usa en el header `Authorization: Bearer <token>`."
        ),
    },
    {
        "name": "Archivos",
        "description": (
            "Carga y consulta de archivos. "
            "El archivo siempre se guarda en S3 independientemente del resultado de validación. "
            "Requiere scope `uploads:write` para subir y `uploads:read` para listar."
        ),
    },
    {
        "name": "Esquemas de Validación",
        "description": (
            "Configuración dinámica de reglas de validación por combinación `project_type + file_type`. "
            "Cada vez que se actualiza un esquema se crea una nueva versión — la más reciente es la que aplica. "
            "Requiere scope `admin:schemas:write` o `admin:schemas:read`."
        ),
    },
    {
        "name": "API Keys",
        "description": (
            "Gestión de API keys. El `raw_key` se retorna **una sola vez** al crear — nunca se vuelve a mostrar. "
            "Revocar una key la marca con `deleted_at` (soft delete) y deja de funcionar inmediatamente. "
            "Requiere scope `admin:keys:manage`."
        ),
    },
    {
        "name": "Usuarios",
        "description": (
            "Gestión de usuarios del sistema. "
            "Requiere scope `admin:users:manage`."
        ),
    },
    {
        "name": "Equipos",
        "description": (
            "Gestión de equipos y membresías. Un usuario puede pertenecer a múltiples equipos con rol MEMBER o LEAD. "
            "Requiere scope `admin:users:manage`."
        ),
    },
    {
        "name": "Sistema",
        "description": "Health check del servicio.",
    },
]

_META = {
    "request_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "timestamp": "2026-06-24T10:00:00Z",
    "api_version": "v1",
}

_ERROR_401 = {
    "description": "Credenciales inválidas o ausentes",
    "content": {
        "application/json": {
            "example": {
                "success": False,
                "data": None,
                "error": {
                    "code": "AUTH_INVALID_CREDENTIALS",
                    "message": "Invalid or missing credentials.",
                    "details": None,
                },
                "meta": _META,
            }
        }
    },
}

_ERROR_403 = {
    "description": "La API key no tiene el scope requerido",
    "content": {
        "application/json": {
            "example": {
                "success": False,
                "data": None,
                "error": {
                    "code": "AUTH_INSUFFICIENT_PERMISSIONS",
                    "message": "API key is missing required scopes: ['uploads:write']",
                    "details": None,
                },
                "meta": _META,
            }
        }
    },
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


_servers = [{"url": f"/{settings.APP_ENV}"}] if settings.APP_ENV != "local" else None

app = FastAPI(
    title="File Uploader",
    version="1.0.0",
    docs_url=None,
    servers=_servers,
    description="""
Servicio de carga y validación de documentos.

## Autenticación

Todos los endpoints (excepto `/health`) requieren autenticación por uno de estos métodos:

| Método | Header |
|---|---|
| JWT | `Authorization: Bearer <token>` |
| API Key | `X-API-Key: <raw_key>` |

## Envelope de respuesta

Toda respuesta sigue el mismo formato:

```json
{
  "success": true,
  "data": { ... },
  "error": null,
  "meta": { "request_id": "uuid", "timestamp": "...", "api_version": "v1" }
}
```

Verifica siempre `success` primero. Si es `false`, lee `error.code` para determinar la acción.
""",
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)

app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)


@app.middleware("http")
async def attach_request_id(request: Request, call_next):
    request.state.request_id = uuid.uuid4()
    response = await call_next(request)
    response.headers["X-Request-ID"] = str(request.state.request_id)
    return response


@app.get("/docs", include_in_schema=False)
async def custom_docs(request: Request) -> HTMLResponse:
    root_path = request.scope.get("root_path", "").rstrip("/")
    # Fallback: if Mangum doesn't propagate root_path, derive it from the stage name
    if not root_path and settings.APP_ENV != "local":
        root_path = f"/{settings.APP_ENV}"
    return get_swagger_ui_html(
        openapi_url=f"{root_path}/openapi.json",
        title="File Uploader",
    )


app.include_router(v1_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["Sistema"])
async def health():
    """Verifica que el servicio está corriendo."""
    return {"status": "ok", "service": settings.APP_NAME, "version": "1.0.0"}


# AWS Lambda entry point — Mangum translates API Gateway events to ASGI.
# lifespan="off": Lambda containers don't support ASGI lifespan startup/shutdown events.
try:
    from mangum import Mangum
    handler = Mangum(app, lifespan="off")
except ImportError:
    pass  # Not installed in local dev — uvicorn is used instead
