"""
BE Unlimited ERP — Complete API Entry Point
"""

import sys
import os

# ── FIX: Dynamic Path Injection ───────────────────────────
# إضافة المجلد الرئيسي ومسار الـ realtime إلى مسار بحث بايثون
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REALTIME_DIR = r"D:\be-unlimited-FULL\be-unlimited-full\realtime\be-unlimited-realtime"

if BASE_DIR not in sys.path: sys.path.append(BASE_DIR)
if REALTIME_DIR not in sys.path: sys.path.append(REALTIME_DIR)

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import time
import logging

from app.core.config import settings
from app.realtime_main import realtime_lifespan
from app.realtime_main import realtime_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
logger = logging.getLogger(__name__)

# ── Combined Lifespan ──────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=" * 60)
    logger.info("  BE Unlimited ERP v4.2.1 — Starting...")
    logger.info("=" * 60)
    async with realtime_lifespan(app):
        logger.info("✅ All systems operational")
        yield
    logger.info("BE Unlimited ERP — Shutdown complete")

# ── App ────────────────────────────────────────────────────
app = FastAPI(
    title="BE Unlimited ERP",
    version="4.2.1",
    docs_url="/api/docs",
    lifespan=lifespan,
)

# ── Middleware & Routers ───────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# [باقي الـ Middleware والـ Routers كما هي...]
from app.api.v1.router import api_router
from app.api.accounting_main import accounting_main_router

app.include_router(api_router, prefix="/api/v1")
app.include_router(accounting_main_router, prefix="/api/v1")
app.include_router(realtime_router, prefix="/api/v1")

@app.get("/")
async def root():
    return {"status": "operational", "system": "BE Unlimited ERP"}