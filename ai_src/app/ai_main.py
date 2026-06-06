"""
BE Unlimited ERP — AI Layer Main Router
========================================
يجمع كل الـ AI endpoints في مكان واحد
"""

from fastapi import APIRouter
from app.ai.forecasting.sales_forecasting import forecast_router
from app.ai.anomaly.anomaly_detection import inventory_router, anomaly_router
from app.ai.assistant.erp_assistant import assistant_router, alerts_router
from app.monitoring.monitoring import monitoring_router

ai_main_router = APIRouter()
ai_main_router.include_router(forecast_router)
ai_main_router.include_router(inventory_router)
ai_main_router.include_router(anomaly_router)
ai_main_router.include_router(assistant_router)
ai_main_router.include_router(alerts_router)
ai_main_router.include_router(monitoring_router)
