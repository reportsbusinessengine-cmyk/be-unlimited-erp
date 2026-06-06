"""
BE Unlimited ERP — Demo SaaS Server
=====================================
demo.be-unlimited.com

Features:
- بيانات Demo قوية ومتنوعة لكل قطاع
- Auto-reset كل 24 ساعة (لا أحد يخرب Demo)
- Multi-tenant: كل شركة لها بيانات منفصلة
- Read-only للزوار + Write للـ Demo accounts
- Rate limiting مشدد
- Health checks سريعة
"""

from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import asyncio
import logging
import time

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 BE Unlimited Demo Server Starting...")

    # Seed demo data on startup
    from app.seed.demo_seeder import DemoSeeder
    seeder = DemoSeeder()
    await seeder.seed_all()
    logger.info("✅ Demo data seeded")

    # Start auto-reset scheduler (every 24h)
    reset_task = asyncio.create_task(_auto_reset_loop())
    logger.info("✅ Auto-reset scheduler started (every 24h)")

    yield

    reset_task.cancel()
    logger.info("Demo server shutdown")


async def _auto_reset_loop():
    """إعادة تعيين البيانات كل 24 ساعة"""
    while True:
        await asyncio.sleep(86400)  # 24h
        try:
            from app.seed.demo_seeder import DemoSeeder
            seeder = DemoSeeder()
            await seeder.seed_all(reset=True)
            logger.info("✅ Demo data auto-reset complete")
        except Exception as e:
            logger.error(f"Auto-reset error: {e}")


app = FastAPI(
    title="BE Unlimited ERP — Demo",
    description="نظام ERP تجريبي — demo.be-unlimited.com",
    version="4.2.1",
    docs_url="/api/docs",
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_demo_headers(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Demo-Server"] = "BE-Unlimited-Demo"
    response.headers["X-Response-Time"] = f"{ms}ms"
    response.headers["X-Data-Reset"] = "Every 24 hours"
    return response


# ── Include demo routers ───────────────────────────────────
from app.demo.demo_router import demo_router
from app.api.demo_api import api_router

app.include_router(demo_router, prefix="/demo")
app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "system": "BE Unlimited ERP — Demo Server",
        "version": "4.2.1",
        "url": "https://demo.be-unlimited.com",
        "docs": "/api/docs",
        "status": "operational",
        "data_reset": "Every 24 hours automatically",
        "demo_accounts": [
            {"company": "مجموعة النيل للتوزيع",   "username": "admin",  "password": "demo2026", "sector": "distribution"},
            {"company": "مستشفى النور الطبية",     "username": "doctor", "password": "demo2026", "sector": "hospital"},
            {"company": "شركة الدلتا للمقاولات",   "username": "pm",     "password": "demo2026", "sector": "construction"},
            {"company": "مصنع الأمل للصناعات",     "username": "plant",  "password": "demo2026", "sector": "manufacturing"},
        ],
        "note": "⚠️ بيانات تجريبية فقط — تُحذف كل 24 ساعة",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "uptime": "99.9%",
    }


@app.get("/reset-info")
async def reset_info():
    """معلومات آخر reset وموعد القادم"""
    from app.seed.demo_seeder import DemoSeeder
    return await DemoSeeder().get_reset_info()
