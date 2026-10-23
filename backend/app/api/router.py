"""Gom router các module dưới /api/v1. Module mới: include_router thêm một dòng."""

from fastapi import APIRouter

from app.modules.auth.router import router as auth_router
from app.modules.rooms.router import router as rooms_router
from app.modules.users.router import router as users_router

api_router = APIRouter()
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(users_router, prefix="/users", tags=["users"])
api_router.include_router(rooms_router, prefix="/rooms", tags=["rooms"])
