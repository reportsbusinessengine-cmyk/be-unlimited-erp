"""
Cost Centers & Budget Engine — مراكز التكلفة والميزانية
=========================================================
مهم جداً للمقاولات والمصانع والمستشفيات

يتيح:
- توزيع المصروفات على مشاريع / أقسام / فروع
- مقارنة الفعلي بالمخطط (Actual vs Budget)
- تحليل الانحرافات (Variance Analysis)
- تقرير أداء مراكز التكلفة
"""

from decimal import Decimal
from datetime import datetime, date
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from pydantic import BaseModel

from app.db.session import get_db
from app.models.accounting_models import CostCenter, JournalLine, JournalEntry, Account
from app.core.permissions import require_permission

router = APIRouter(prefix="/cost-centers", tags=["Cost Centers & Budget"])


# ── Schemas ────────────────────────────────────────────────
class CostCenterIn(BaseModel):
    code: str
    name_ar: str
    name_en: Optional[str] = None
    center_type: str = "department"   # department | project | branch | product_line
    parent_id: Optional[str] = None
    budget: Decimal = Decimal("0")

class BudgetLineIn(BaseModel):
    cost_center_id: str
    account_code: str
    period_year: int
    period_month: Optional[int] = None   # None = سنوي
    budgeted_amount: Decimal


# ── Budget Model (in-memory for now, extend to DB as needed) ──
class BudgetEntry:
    """ميزانية مركز التكلفة"""
    def __init__(self, cost_center_id, account_code, year, month, amount):
        self.cost_center_id = cost_center_id
        self.account_code = account_code
        self.year = year
        self.month = month
        self.budgeted_amount = amount


# ══════════════════════════════════════════════════════════
#  COST CENTER CRUD
# ══════════════════════════════════════════════════════════

@router.get("")
async def list_cost_centers(
    center_type: Optional[str] = Query(None),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [CostCenter.tenant_id == tid, CostCenter.is_active == True]
    if center_type:
        filters.append(CostCenter.center_type == center_type)

    result = await db.scalars(
        select(CostCenter).where(and_(*filters)).order_by(CostCenter.code)
    )
    centers = result.all()

    output = []
    for c in centers:
        # احسب المصروف الفعلي من القيود
        actual = await db.scalar(
            select(func.coalesce(func.sum(JournalLine.debit_amount), 0))
            .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
            .join(Account, JournalLine.account_id == Account.id)
            .where(
                JournalLine.tenant_id == tid,
                JournalLine.cost_center_id == c.id,
                Account.account_type.in_(["expense", "cogs"]),
                JournalEntry.status == "posted",
            )
        ) or Decimal("0")

        budget_used_pct = (
            float(Decimal(str(actual)) / c.budget * 100)
            if c.budget > 0 else 0
        )

        output.append({
            "id": c.id, "code": c.code, "name_ar": c.name_ar,
            "center_type": c.center_type, "parent_id": c.parent_id,
            "budget": float(c.budget),
            "actual_expense": float(actual),
            "remaining_budget": float(c.budget - Decimal(str(actual))),
            "budget_used_pct": round(budget_used_pct, 1),
            "status": (
                "over_budget" if actual > c.budget and c.budget > 0
                else "warning" if budget_used_pct > 80
                else "ok"
            ),
        })
    return output


@router.post("", status_code=201)
async def create_cost_center(
    body: CostCenterIn,
    user: dict = Depends(require_permission("accounts:create")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    cc = CostCenter(tenant_id=tid, **body.model_dump())
    db.add(cc)
    await db.commit()
    await db.refresh(cc)
    return {"id": cc.id, "code": cc.code, "name_ar": cc.name_ar}


@router.put("/{cc_id}/budget")
async def update_budget(
    cc_id: str,
    budget: Decimal = Query(...),
    user: dict = Depends(require_permission("accounts:update")),
    db: AsyncSession = Depends(get_db),
):
    cc = await db.scalar(
        select(CostCenter).where(
            CostCenter.id == cc_id, CostCenter.tenant_id == user["tenant_id"]
        )
    )
    if not cc:
        raise HTTPException(404, "مركز التكلفة غير موجود")
    cc.budget = budget
    await db.commit()
    return {"message": "تم تحديث الميزانية", "budget": float(budget)}


# ══════════════════════════════════════════════════════════
#  COST CENTER REPORT — الفعلي مقابل المخطط
# ══════════════════════════════════════════════════════════

@router.get("/{cc_id}/report")
async def cost_center_report(
    cc_id: str,
    from_date: date = Query(...),
    to_date: date = Query(...),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    cc = await db.scalar(
        select(CostCenter).where(CostCenter.id == cc_id, CostCenter.tenant_id == tid)
    )
    if not cc:
        raise HTTPException(404, "مركز التكلفة غير موجود")

    tz = datetime.now().astimezone().tzinfo
    fd = datetime.combine(from_date, datetime.min.time())
    td = datetime.combine(to_date, datetime.max.time())

    # جمع المصروفات حسب نوع الحساب
    expense_result = await db.execute(
        select(
            Account.code,
            Account.name_ar,
            Account.account_type,
            func.coalesce(func.sum(JournalLine.debit_amount), 0).label("total"),
        )
        .join(JournalLine, Account.id == JournalLine.account_id)
        .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
        .where(
            JournalLine.tenant_id == tid,
            JournalLine.cost_center_id == cc_id,
            JournalEntry.status == "posted",
            JournalEntry.entry_date >= fd,
            JournalEntry.entry_date <= td,
            Account.account_type.in_(["expense", "cogs"]),
        )
        .group_by(Account.code, Account.name_ar, Account.account_type)
        .order_by(Account.code)
    )
    rows = expense_result.all()

    total_actual = sum(Decimal(str(r.total)) for r in rows)
    variance = cc.budget - total_actual

    return {
        "cost_center": {
            "id": cc.id, "code": cc.code,
            "name": cc.name_ar, "type": cc.center_type,
        },
        "period": {"from": str(from_date), "to": str(to_date)},
        "budget": float(cc.budget),
        "actual": float(total_actual),
        "variance": float(variance),
        "variance_pct": float(variance / cc.budget * 100) if cc.budget > 0 else 0,
        "is_over_budget": total_actual > cc.budget,
        "breakdown": [
            {
                "account_code": r.code,
                "account_name": r.name_ar,
                "actual": float(r.total),
            }
            for r in rows
        ],
    }


@router.get("/report/all")
async def all_cost_centers_report(
    from_date: date = Query(...),
    to_date: date = Query(...),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """تقرير مقارنة كل مراكز التكلفة"""
    tid = user["tenant_id"]
    fd = datetime.combine(from_date, datetime.min.time())
    td = datetime.combine(to_date, datetime.max.time())

    centers = await db.scalars(
        select(CostCenter).where(CostCenter.tenant_id == tid, CostCenter.is_active == True)
    )

    report = []
    total_budget = Decimal("0")
    total_actual = Decimal("0")

    for cc in centers.all():
        actual = await db.scalar(
            select(func.coalesce(func.sum(JournalLine.debit_amount), 0))
            .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
            .join(Account, JournalLine.account_id == Account.id)
            .where(
                JournalLine.tenant_id == tid,
                JournalLine.cost_center_id == cc.id,
                Account.account_type.in_(["expense", "cogs"]),
                JournalEntry.status == "posted",
                JournalEntry.entry_date >= fd,
                JournalEntry.entry_date <= td,
            )
        ) or Decimal("0")

        total_budget += cc.budget
        total_actual += Decimal(str(actual))

        report.append({
            "code": cc.code,
            "name": cc.name_ar,
            "type": cc.center_type,
            "budget": float(cc.budget),
            "actual": float(actual),
            "variance": float(cc.budget - Decimal(str(actual))),
            "pct_used": round(float(Decimal(str(actual)) / cc.budget * 100), 1) if cc.budget > 0 else 0,
            "status": "over" if Decimal(str(actual)) > cc.budget and cc.budget > 0 else "ok",
        })

    report.sort(key=lambda x: x["pct_used"], reverse=True)

    return {
        "period": {"from": str(from_date), "to": str(to_date)},
        "summary": {
            "total_budget": float(total_budget),
            "total_actual": float(total_actual),
            "total_variance": float(total_budget - total_actual),
            "centers_over_budget": sum(1 for r in report if r["status"] == "over"),
        },
        "centers": report,
    }
