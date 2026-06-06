"""
Real-Time Module — Main Router & FastAPI Integration
======================================================
يجمع كل الـ routers ويربطها بـ FastAPI startup/shutdown
"""

from fastapi import FastAPI, APIRouter
from contextlib import asynccontextmanager
import asyncio
import logging

from app.events.event_bus import get_event_bus
from app.websocket.manager import ws_manager
from app.websocket.endpoints import router as ws_router, http_router as ws_http_router
from app.notifications.notification_service import notification_service, notif_router
from app.workers.approval_engine import router as approvals_router
from app.workers.fleet_tracking import router as fleet_tracking_router

logger = logging.getLogger(__name__)

# ── Main real-time router ──────────────────────────────────
realtime_router = APIRouter()
realtime_router.include_router(ws_router)
realtime_router.include_router(ws_http_router)
realtime_router.include_router(notif_router)
realtime_router.include_router(approvals_router)
realtime_router.include_router(fleet_tracking_router)


# ── Lifespan (startup / shutdown) ─────────────────────────
@asynccontextmanager
async def realtime_lifespan(app: FastAPI):
    """يُشغَّل عند بدء الـ API ويُوقَف عند إيقافه"""

    logger.info("🚀 Starting Real-Time Infrastructure...")

    # 1. ربط Redis
    bus = get_event_bus()
    await bus.connect()
    logger.info("✅ Event Bus (Redis) connected")

    # 2. بدء Notification Listener في background
    notif_task = asyncio.create_task(
        notification_service.start_listener(),
        name="notification_listener"
    )
    logger.info("✅ Notification Service started")

    # 3. بدء WebSocket Heartbeat
    heartbeat_task = asyncio.create_task(
        ws_manager.heartbeat_loop(interval=30),
        name="ws_heartbeat"
    )
    logger.info("✅ WebSocket Heartbeat started")

    logger.info("🟢 Real-Time Infrastructure fully operational")

    yield  # التطبيق يعمل هنا

    # Shutdown
    logger.info("🔴 Shutting down Real-Time Infrastructure...")
    notification_service.stop()
    notif_task.cancel()
    heartbeat_task.cancel()
    await bus.disconnect()
    logger.info("✅ Real-Time shutdown complete")
