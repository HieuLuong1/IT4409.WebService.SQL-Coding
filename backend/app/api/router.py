"""Gom router các module dưới /api/v1. Module mới: include_router thêm một dòng."""

from fastapi import APIRouter

from app.modules.rooms.router import router as rooms_router
from app.modules.workspace.router import router as workspace_router

api_router = APIRouter()
api_router.include_router(rooms_router, prefix="/rooms", tags=["rooms"])
api_router.include_router(workspace_router, prefix="/workspace", tags=["workspace"])
