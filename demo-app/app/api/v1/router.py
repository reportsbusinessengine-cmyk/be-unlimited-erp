"""
Main API Router — v1
Combines all endpoint routers.
"""

from fastapi import APIRouter
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.sales import router as sales_router
from app.api.v1.endpoints.warehouse import router as warehouse_router
from app.api.v1.endpoints.hr_fleet_admin import hr_router, fleet_router, admin_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(sales_router)
api_router.include_router(warehouse_router)
api_router.include_router(hr_router)
api_router.include_router(fleet_router)
api_router.include_router(admin_router)
