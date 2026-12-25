"""《雪夜酒馆》的 PC 网页与服务入口。"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.api.rooms import router as rooms_router
from src.api.websocket import router as websocket_router
from src.services.room_service import room_service


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """模型在发起决策时加载。进程关闭时取消计时器和模型任务。"""
    try:
        yield
    finally:
        await room_service.shutdown()


app = FastAPI(title="雪夜酒馆", version="1.0.0", lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(rooms_router)
app.include_router(websocket_router)

_PC_BUILD_DIR = Path(__file__).resolve().parents[1] / "front" / "pc-dnd-bot" / "dist"
if _PC_BUILD_DIR.is_dir():
    app.mount("/", StaticFiles(directory=_PC_BUILD_DIR, html=True), name="pc")
