"""
Accounting Module — Main Router
يجمع كل الـ endpoints المحاسبية في مكان واحد
"""

from fastapi import APIRouter
from app.api.accounting_router import router as accounts_router
from app.accounting.engine.cost_centers import router as cost_centers_router
from app.accounting.engine.fixed_assets import assets_router
from app.accounting.tax.tax_engine import tax_router

accounting_main_router = APIRouter()
accounting_main_router.include_router(accounts_router)
accounting_main_router.include_router(cost_centers_router)
accounting_main_router.include_router(assets_router)
accounting_main_router.include_router(tax_router)
