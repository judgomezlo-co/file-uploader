# File Uploader

Servicio de carga y validación de documentos diseñado para ser consumido por agentes de IA. Expone una API REST sincrónica con respuestas tipadas y códigos de error estructurados para facilitar la toma de decisiones automática.

## Características

- Subida de archivos (CSV, XLSX, XLS, Parquet) con enrutamiento a S3 por `project_type` y `file_type`
- Fuzzy matching de nombres de hoja en XLSX (rapidfuzz, umbral 85%)
- Esquemas de validación configurables dinámicamente por tipo: columnas requeridas, tipos de dato y umbrales de nulos
- El archivo **siempre se guarda en S3** — independientemente del resultado de validación
- Autenticación por JWT y API Key con scopes granulares
- Envelope de respuesta consistente `{success, data, error, meta}` en todos los endpoints
- Soft delete en todos los recursos (auditoría completa)
- Migraciones con Alembic

## Stack

| Capa | Tecnología |
|---|---|
| API | FastAPI + Pydantic v2 |
| Base de datos | PostgreSQL 16 + SQLAlchemy 2.0 async |
| Migraciones | Alembic (async) |
| Storage | AWS S3 / LocalStack (local) |
| Auth | JWT (python-jose) + bcrypt |
| Validación XLSX | pandas + openpyxl + rapidfuzz |
| Runtime local | Docker Compose + LocalStack v3 |
| Destino de despliegue | AWS ECS Fargate |

## Estructura

```
file_uploader/
├── app/
│   ├── api/v1/
│   │   ├── auth.py           # Login, /me
│   │   ├── uploads.py        # Subida y listado de archivos
│   │   ├── router.py
│   │   └── admin/
│   │       ├── schemas.py    # Esquemas de validación
│   │       ├── keys.py       # API keys
│   │       ├── users.py      # Usuarios
│   │       └── teams.py      # Equipos y membresías
│   ├── core/
│   │   ├── config.py         # Settings (pydantic-settings)
│   │   ├── dependencies.py   # get_current_user, require_scope
│   │   ├── exceptions.py     # AppError y handlers
│   │   └── security.py       # JWT, bcrypt, API key generation
│   ├── db/
│   │   ├── session.py        # Engine async + pool
│   │   └── migrations/       # Alembic
│   ├── models/               # SQLAlchemy ORM (AuditMixin en todos)
│   ├── schemas/v1/           # Pydantic request/response
│   ├── services/
│   │   ├── s3.py             # Upload a S3
│   │   ├── sheets.py         # Fuzzy matching de hojas XLSX
│   │   └── validation.py     # Validación contra esquema
│   └── main.py
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml
├── docs/                     # Documentación para agentes
├── scripts/
│   └── localstack_init.sh    # Crea el bucket en LocalStack
├── tests/
├── .env.example
└── pyproject.toml
```

## Inicio rápido (local)

### 1. Requisitos

- Docker + Docker Compose
- Python 3.12+

### 2. Configuración

```bash
cp .env.example .env
# Edita .env si necesitas cambiar valores (por defecto funciona para local)
```

### 3. Levantar servicios

```bash
cd docker
docker compose up --build
```

Servicios disponibles:
- API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs
- PostgreSQL: `localhost:5432`
- LocalStack S3: `localhost:4566`

### 4. Ejecutar migraciones

```bash
docker compose exec app alembic upgrade head
```

### 5. Crear el primer usuario administrador

No hay endpoint público de registro. El primer admin se crea directamente:

```bash
docker compose exec app python3 -c "
import asyncio
from app.db.session import AsyncSessionLocal
from app.models.user import User
from app.core.security import hash_password

async def main():
    async with AsyncSessionLocal() as db:
        user = User(email='admin@example.com', hashed_password=hash_password('admin123'), is_active=True)
        db.add(user)
        await db.commit()
        print('Usuario creado:', user.email)

asyncio.run(main())
"
```

### 6. Crear bucket S3 en LocalStack (si no se creó automáticamente)

```bash
docker compose exec localstack awslocal s3 mb s3://file-uploader-bucket --region us-east-1
```

## Autenticación

### JWT

```bash
# 1. Obtener token
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "admin123"}'

# 2. Usar token
curl http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer <access_token>"
```

### API Key

```bash
# 1. Crear key (requiere JWT de admin)
curl -X POST http://localhost:8000/api/v1/admin/keys \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Mi agente",
    "scopes": ["uploads:write", "uploads:read"],
    "owner_id": "<user_uuid>"
  }'

# 2. Usar key (el raw_key solo aparece una vez al crearla)
curl http://localhost:8000/api/v1/uploads \
  -H "X-API-Key: <raw_key>"
```

## Scopes disponibles

| Scope | Permite |
|---|---|
| `uploads:write` | Subir archivos |
| `uploads:read` | Ver historial de uploads |
| `admin:schemas:write` | Crear y eliminar esquemas de validación |
| `admin:schemas:read` | Listar esquemas de validación |
| `admin:keys:manage` | Crear y revocar API keys |
| `admin:users:manage` | Crear usuarios, equipos y asignar membresías |

Los usuarios con JWT tienen todos los scopes.

## Subir un archivo

```bash
curl -X POST http://localhost:8000/api/v1/uploads \
  -H "X-API-Key: <raw_key>" \
  -F "file=@reporte.csv" \
  -F "project_type=credito" \
  -F "file_type=reporte_mensual"
```

Para XLSX con fuzzy matching de hoja:

```bash
curl -X POST http://localhost:8000/api/v1/uploads \
  -H "X-API-Key: <raw_key>" \
  -F "file=@informe.xlsx" \
  -F "project_type=credito" \
  -F "file_type=reporte_mensual" \
  -F "sheet_name=eportecredito"   # Se resuelve a 'reporteCredito' si score >= 85%
```

## Esquemas de validación

```bash
curl -X POST http://localhost:8000/api/v1/admin/schemas \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "project_type": "credito",
    "file_type": "reporte_mensual",
    "columns": [
      {"name": "cliente_id", "dtype": "string", "nullable": false, "null_threshold": 0},
      {"name": "monto",      "dtype": "float",  "nullable": false, "null_threshold": 5},
      {"name": "fecha",      "dtype": "date",   "nullable": false, "null_threshold": 0}
    ]
  }'
```

Si ya existe un esquema para esa combinación se crea una nueva versión. La más reciente es la que se aplica.

## Envelope de respuesta

Todas las respuestas siguen el mismo formato:

```json
{
  "success": true,
  "data": { ... },
  "error": null,
  "meta": {
    "request_id": "uuid",
    "timestamp": "2026-06-24T10:00:00Z",
    "api_version": "v1"
  }
}
```

Cuando `success` es `false`:

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "VALIDATION_COLUMN_MISSING",
    "message": "Required columns are missing.",
    "details": {"missing": ["fecha"]}
  },
  "meta": { ... }
}
```

Ver todos los códigos de error en [`docs/error-codes.md`](docs/error-codes.md).

## Tests

```bash
# Dentro del contenedor
docker compose exec app pytest -v

# Local (requiere aiosqlite)
pip install -e ".[dev]"
pytest -v
```

## Despliegue en producción (ECS Fargate)

En producción **no se usan credenciales AWS en variables de entorno**. El ECS Task Role tiene los permisos necesarios para S3 y Secrets Manager, y boto3 los toma automáticamente.

Variables de entorno que deben cambiar:

```bash
APP_ENV=production
AWS_ENDPOINT_URL=              # Vacío — boto3 usa IAM role
USE_SECRETS_MANAGER=true
SECRETS_MANAGER_SECRET_ID=file-uploader/production
```

El secreto en Secrets Manager debe ser un JSON con las mismas claves que `.env.example`.

CI/CD está configurado en `.github/workflows/`:
- `ci.yml` — lint (black, ruff, bandit) + tests en cada PR
- `deploy.yml` — build, push a ECR y deploy a ECS en merge a `main` (OIDC, sin claves estáticas)

## Documentación para agentes

| Documento | Contenido |
|---|---|
| [`docs/integration.md`](docs/integration.md) | Guía de integración paso a paso |
| [`docs/auth.md`](docs/auth.md) | Flujo de autenticación y gestión de tokens |
| [`docs/error-codes.md`](docs/error-codes.md) | Taxonomía completa de códigos de error |
| [`docs/data-models.md`](docs/data-models.md) | Modelos de datos y campos |
| [`docs/examples/`](docs/examples/) | Ejemplos JSON de requests y responses |
