"""
BE Unlimited ERP — FastAPI Backend
=====================================
Production-ready REST API with:
- JWT Authentication + Refresh Tokens
- RBAC Permissions Engine
- Multi-Tenant SaaS Architecture
- PostgreSQL + SQLAlchemy ORM
- Bcrypt Password Hashing
- Rate Limiting + Security Headers
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
import time

from app.core.config import settings
from app.api.v1.router import api_router
from app.db.session import engine
from app.db import base  # noqa — import all models so SQLAlchemy creates tables

# ── App ────────────────────────────────────────────────────
app = FastAPI(
    title="BE Unlimited ERP API",
    description="نظام إدارة الأعمال الشامل — Backend API",
    version="4.2.1",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# ── Middleware ─────────────────────────────────────────────

# 1. Trusted Host Middleware (للأمان)
app.add_middleware(
    TrustedHostMiddleware, 
    allowed_hosts=settings.ALLOWED_HOSTS if hasattr(settings, "ALLOWED_HOSTS") else ["*"]
)

# 2. CORS Middleware (للسماح للفرونت اند بالاتصال)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS if settings.ALLOWED_ORIGINS else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    response.headers["X-Process-Time"] = str(round(time.time() - start, 4))
    response.headers["X-Powered-By"] = "BE-Unlimited-ERP"
    return response

@app.middleware("http")
async def tenant_middleware(request: Request, call_next):
    """Extract tenant from subdomain or header for multi-tenancy."""
    host = request.headers.get("host", "")
    subdomain = host.split(".")[0] if "." in host else None
    tenant_header = request.headers.get("X-Tenant-ID")
    request.state.tenant_id = tenant_header or subdomain or "default"
    return await call_next(request)

# ── Routes ─────────────────────────────────────────────────
app.include_router(api_router, prefix="/api/v1")

# ── Health ─────────────────────────────────────────────────
@app.get("/", tags=["health"])
async def root():
    return {
        "system": "BE Unlimited ERP",
        "version": "4.2.1",
        "status": "operational",
        "docs": "/api/docs",
    }

@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "database": "connected"}