"""Gom router các module dưới /api/v1. Module mới: include_router thêm một dòng."""

from fastapi import APIRouter

from app.modules.admin.router import router as admin_router
from app.modules.auth.router import router as auth_router
from app.modules.lectures.router import router as lectures_router
from app.modules.rooms.router import router as rooms_router
from app.modules.users.router import router as users_router
from app.modules.workspace.realtime import router as workspace_realtime_router
from app.modules.workspace.router import router as workspace_router

api_router = APIRouter()
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(users_router, prefix="/users", tags=["users"])
api_router.include_router(admin_router, prefix="/admin", tags=["admin"])
api_router.include_router(rooms_router, prefix="/rooms", tags=["rooms"])
api_router.include_router(workspace_router, prefix="/workspace", tags=["workspace"])
api_router.include_router(workspace_realtime_router, prefix="/workspace", tags=["workspace"])
api_router.include_router(lectures_router, prefix="/lectures", tags=["lectures"])
