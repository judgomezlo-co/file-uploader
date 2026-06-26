from fastapi import APIRouter

from app.api.v1 import auth, uploads
from app.api.v1.admin import keys, schemas, teams, users

router = APIRouter()

router.include_router(auth.router)
router.include_router(uploads.router)

admin_router = APIRouter(prefix="/admin")
admin_router.include_router(schemas.router)
admin_router.include_router(keys.router)
admin_router.include_router(users.router)
admin_router.include_router(teams.router)

router.include_router(admin_router)
