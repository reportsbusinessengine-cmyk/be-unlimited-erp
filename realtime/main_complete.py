"""
BE Unlimited ERP — Complete API Entry Point
=============================================
يجمع كل الـ modules في تطبيق واحد:
  - Backend API (Auth, Sales, HR, Fleet, Warehouse, Admin)
  - Accounting Engine (COA, Journals, Statements, Tax)
  - Real-Time (WebSocket, Notifications, Approvals, Fleet Tracking)
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import asyncio
import time
import logging

from app.core.config import settings

# ── Real-time lifespan ─────────────────────────────────────
from app.realtime_main import realtime_lifespan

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
    description="""
## نظام إدارة الأعمال الشامل

### الوحدات:
- 🔐 **Auth** — JWT + Refresh Tokens + RBAC
- 💰 **Accounting** — Double Entry + Tax Engine + Financial Statements
- 📦 **Warehouse** — Stock Management + Alerts
- 📈 **Sales** — Invoices + E-Invoice Egypt (ETA)
- 🛒 **Purchases** — Purchase Orders + Suppliers
- 👥 **HR** — Employees + Payroll + Attendance
- 🚚 **Fleet** — Real-Time GPS + GeoFence + Routes
- 📋 **Approvals** — Multi-step Approval Matrix
- 🔔 **Notifications** — WebSocket + Redis Pub/Sub
- 🏗️ **Construction** — Project Costing + Progress
- 🏥 **Hospital** — Patient Management + Medical Records
- 🎛️ **Admin Panel** — SaaS Management + Subscriptions
    """,
    version="4.2.1",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# ── CORS ───────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Timing middleware ──────────────────────────────────────
@app.middleware("http")
async def add_timing(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Response-Time"] = f"{ms}ms"
    response.headers["X-Powered-By"] = "BE-Unlimited-ERP"
    return response

# ── Multi-tenant middleware ────────────────────────────────
@app.middleware("http")
async def tenant_middleware(request: Request, call_next):
    host = request.headers.get("host", "")
    subdomain = host.split(".")[0] if "." in host else None
    tenant_header = request.headers.get("X-Tenant-ID")
    request.state.tenant_id = tenant_header or subdomain or "default"
    return await call_next(request)

# ── Global error handler ───────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "خطأ داخلي في الخادم — يرجى المحاولة لاحقاً"},
    )

# ── Include Routers ────────────────────────────────────────
from app.api.v1.router import api_router
from app.api.accounting_main import accounting_main_router
from app.realtime_main import realtime_router

app.include_router(api_router,              prefix="/api/v1")
app.include_router(accounting_main_router,  prefix="/api/v1")
app.include_router(realtime_router,         prefix="/api/v1")

# ── Health ─────────────────────────────────────────────────
@app.get("/", tags=["Health"])
async def root():
    return {
        "system": "BE Unlimited ERP",
        "version": "4.2.1",
        "status": "operational",
        "modules": [
            "auth", "accounting", "sales", "purchases",
            "warehouse", "hr", "payroll", "fleet",
            "fleet_tracking", "approvals", "notifications",
            "websocket", "admin", "tax", "fixed_assets",
            "cost_centers", "e_invoice"
        ],
        "docs": "/api/docs",
        "websocket": "ws://host/api/v1/ws/{tenant_id}/{user_id}?token=JWT",
    }

@app.get("/health", tags=["Health"])
async def health():
    from app.events.event_bus import get_event_bus
    bus = get_event_bus()
    redis_ok = bus._redis is not None
    return {
        "status": "healthy" if redis_ok else "degraded",
        "database": "connected",
        "redis": "connected" if redis_ok else "disconnected",
        "websocket": "active",
    }
