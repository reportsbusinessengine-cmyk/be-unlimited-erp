"""
Fixed Assets & Depreciation Engine — الأصول الثابتة والاهتلاك
===============================================================
- تسجيل الأصول الثابتة
- حساب الاهتلاك (القسط الثابت / المتناقص)
- ترحيل قيود الاهتلاك الشهري تلقائياً
- جدول الاهتلاك الكامل
- بيع / التخلص من الأصل
"""

from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, date
from typing import Optional, List, Dict, Any
import uuid

from sqlalchemy import String, Numeric, Integer, Date, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.session import Base
from app.accounting.engine.posting_engine import PostingEngine


def gen_uuid() -> str:
    return str(uuid.uuid4())


# ── Fixed Asset Model ──────────────────────────────────────
class FixedAsset(Base):
    __tablename__ = "fixed_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36))
    cost_center_id: Mapped[Optional[str]] = mapped_column(String(36))

    asset_code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(300))
    asset_type: Mapped[str] = mapped_column(String(30))
    # building | machinery | vehicle | it | furniture | land | other

    # قيم الأصل
    purchase_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    salvage_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    # القيمة التخريدية
    useful_life_years: Mapped[int] = mapped_column(Integer)

    # التواريخ
    purchase_date: Mapped[date] = mapped_column(Date)
    in_service_date: Mapped[date] = mapped_column(Date)

    # طريقة الاهتلاك
    depreciation_method: Mapped[str] = mapped_column(String(20), default="straight_line")
    # straight_line | declining_balance | sum_of_years

    # حسابات مرتبطة
    asset_account_code: Mapped[str] = mapped_column(String(20))
    accum_dep_account_code: Mapped[str] = mapped_column(String(20))
    dep_expense_account_code: Mapped[str] = mapped_column(String(20))

    # مجمع الاهتلاك
    accumulated_depreciation: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)

    # حالة الأصل
    status: Mapped[str] = mapped_column(String(20), default="active")
    # active | disposed | sold | idle

    disposal_date: Mapped[Optional[date]] = mapped_column(Date)
    disposal_proceeds: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def depreciable_amount(self) -> Decimal:
        return self.purchase_cost - self.salvage_value

    @property
    def annual_depreciation(self) -> Decimal:
        if self.depreciation_method == "straight_line":
            return self.depreciable_amount / self.useful_life_years
        return Decimal("0")

    @property
    def monthly_depreciation(self) -> Decimal:
        return (self.annual_depreciation / 12).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @property
    def net_book_value(self) -> Decimal:
        return self.purchase_cost - self.accumulated_depreciation


# ── Depreciation Schedule ──────────────────────────────────
def generate_depreciation_schedule(asset: FixedAsset) -> List[Dict[str, Any]]:
    """توليد جدول الاهتلاك الكامل لأصل"""
    schedule = []
    book_value = asset.purchase_cost
    accum = Decimal("0")

    for year in range(1, asset.useful_life_years + 1):
        if asset.depreciation_method == "straight_line":
            annual_dep = asset.annual_depreciation

        elif asset.depreciation_method == "declining_balance":
            rate = Decimal("2") / asset.useful_life_years   # Double Declining
            annual_dep = book_value * rate
            if book_value - annual_dep < asset.salvage_value:
                annual_dep = book_value - asset.salvage_value

        elif asset.depreciation_method == "sum_of_years":
            n = asset.useful_life_years
            syd = n * (n + 1) / 2
            remaining_years = asset.useful_life_years - year + 1
            annual_dep = asset.depreciable_amount * Decimal(str(remaining_years)) / Decimal(str(syd))

        else:
            annual_dep = asset.annual_depreciation

        if annual_dep <= 0 or book_value <= asset.salvage_value:
            break

        annual_dep = min(annual_dep, book_value - asset.salvage_value)
        accum += annual_dep
        book_value -= annual_dep

        dep_year = asset.in_service_date.year + year - 1
        schedule.append({
            "year": year,
            "calendar_year": dep_year,
            "opening_value": float(book_value + annual_dep),
            "depreciation": float(annual_dep),
            "accumulated": float(accum),
            "closing_value": float(book_value),
        })

    return schedule


# ── Fixed Assets API ───────────────────────────────────────
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from pydantic import BaseModel

from app.db.session import get_db
from app.core.permissions import require_permission

assets_router = APIRouter(prefix="/fixed-assets", tags=["Fixed Assets"])


class FixedAssetIn(BaseModel):
    asset_code: str
    name: str
    asset_type: str
    purchase_cost: Decimal
    salvage_value: Decimal = Decimal("0")
    useful_life_years: int
    purchase_date: date
    in_service_date: date
    depreciation_method: str = "straight_line"
    branch_id: Optional[str] = None
    cost_center_id: Optional[str] = None
    notes: Optional[str] = None

    def get_accounts(self) -> Dict[str, str]:
        """حسابات الأصل حسب نوعه"""
        TYPE_MAP = {
            "building":  ("1220", "1221", "5210"),
            "machinery": ("1230", "1231", "5220"),
            "vehicle":   ("1240", "1241", "5230"),
            "it":        ("1250", "1251", "5240"),
            "furniture": ("1250", "1251", "5240"),
            "land":      ("1210", None,   None),
        }
        codes = TYPE_MAP.get(self.asset_type, ("1250", "1251", "5240"))
        return {
            "asset": codes[0],
            "accum_dep": codes[1] or "1251",
            "dep_expense": codes[2] or "5240",
        }


@assets_router.post("", status_code=201)
async def add_fixed_asset(
    body: FixedAssetIn,
    user: dict = Depends(require_permission("accounts:create")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    accounts = body.get_accounts()

    asset = FixedAsset(
        tenant_id=tid,
        asset_code=body.asset_code,
        name=body.name,
        asset_type=body.asset_type,
        purchase_cost=body.purchase_cost,
        salvage_value=body.salvage_value,
        useful_life_years=body.useful_life_years,
        purchase_date=body.purchase_date,
        in_service_date=body.in_service_date,
        depreciation_method=body.depreciation_method,
        branch_id=body.branch_id,
        cost_center_id=body.cost_center_id,
        notes=body.notes,
        asset_account_code=accounts["asset"],
        accum_dep_account_code=accounts["accum_dep"],
        dep_expense_account_code=accounts["dep_expense"],
    )
    db.add(asset)

    # قيد شراء الأصل
    engine = PostingEngine(db, tid)
    from app.accounting.engine.posting_engine import PostingLine, EntryType
    lines = [
        PostingLine(
            account_code=accounts["asset"],
            debit=body.purchase_cost,
            description=f"شراء أصل ثابت — {body.name}",
        ),
        PostingLine(
            account_code="1120",   # البنك
            credit=body.purchase_cost,
            description=f"دفع ثمن — {body.name}",
        ),
    ]
    await engine._create_entry(
        lines=lines,
        description=f"شراء {body.name}",
        entry_type=EntryType.MANUAL,
        entry_date=datetime.combine(body.purchase_date, datetime.min.time()),
        created_by=user["user_id"],
        auto_post=True,
    )

    await db.commit()
    await db.refresh(asset)
    return {
        "id": asset.id,
        "asset_code": asset.asset_code,
        "name": asset.name,
        "purchase_cost": float(asset.purchase_cost),
        "monthly_depreciation": float(asset.monthly_depreciation),
        "annual_depreciation": float(asset.annual_depreciation),
    }


@assets_router.get("")
async def list_assets(
    asset_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [FixedAsset.tenant_id == tid]
    if asset_type: filters.append(FixedAsset.asset_type == asset_type)
    if status: filters.append(FixedAsset.status == status)

    result = await db.scalars(
        select(FixedAsset).where(and_(*filters)).order_by(FixedAsset.asset_code)
    )
    assets = result.all()

    type_labels = {
        "building": "مبانٍ", "machinery": "آلات ومعدات",
        "vehicle": "سيارات", "it": "أجهزة", "land": "أراضي",
    }

    return [{
        "id": a.id, "code": a.asset_code, "name": a.name,
        "type": type_labels.get(a.asset_type, a.asset_type),
        "purchase_cost": float(a.purchase_cost),
        "accumulated_dep": float(a.accumulated_depreciation),
        "net_book_value": float(a.net_book_value),
        "monthly_dep": float(a.monthly_depreciation),
        "status": a.status,
        "in_service_date": str(a.in_service_date),
        "useful_life_years": a.useful_life_years,
    } for a in assets]


@assets_router.get("/{asset_id}/schedule")
async def depreciation_schedule(
    asset_id: str,
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    asset = await db.scalar(
        select(FixedAsset).where(
            FixedAsset.id == asset_id,
            FixedAsset.tenant_id == user["tenant_id"]
        )
    )
    if not asset:
        raise HTTPException(404, "الأصل غير موجود")

    schedule = generate_depreciation_schedule(asset)
    return {
        "asset": {"code": asset.asset_code, "name": asset.name},
        "purchase_cost": float(asset.purchase_cost),
        "salvage_value": float(asset.salvage_value),
        "method": asset.depreciation_method,
        "useful_life_years": asset.useful_life_years,
        "total_depreciable": float(asset.depreciable_amount),
        "monthly_depreciation": float(asset.monthly_depreciation),
        "schedule": schedule,
    }


@assets_router.post("/run-monthly-depreciation")
async def run_monthly_depreciation(
    period_name: str = Query(..., description="مثل: مايو 2026"),
    user: dict = Depends(require_permission("accounts:create")),
    db: AsyncSession = Depends(get_db),
):
    """تشغيل الاهتلاك الشهري لكل الأصول — يُشغَّل مرة في الشهر"""
    tid = user["tenant_id"]
    assets_result = await db.scalars(
        select(FixedAsset).where(
            FixedAsset.tenant_id == tid,
            FixedAsset.status == "active",
        )
    )
    active_assets = assets_result.all()

    engine = PostingEngine(db, tid)
    posted = []
    total_dep = Decimal("0")

    for asset in active_assets:
        if asset.monthly_depreciation <= 0:
            continue
        remaining = asset.depreciable_amount - asset.accumulated_depreciation
        if remaining <= 0:
            continue

        dep_amount = min(asset.monthly_depreciation, remaining)

        result = await engine.post_depreciation(
            asset_name=asset.name,
            asset_type=asset.asset_type,
            amount=dep_amount,
            entry_date=datetime.now(),
            created_by=user["user_id"],
        )

        asset.accumulated_depreciation += dep_amount
        total_dep += dep_amount
        posted.append({
            "asset": asset.name,
            "depreciation": float(dep_amount),
            "entry": result.entry_number,
        })

    await db.commit()
    return {
        "period": period_name,
        "assets_processed": len(posted),
        "total_depreciation": float(total_dep),
        "entries": posted,
    }


@assets_router.post("/{asset_id}/dispose")
async def dispose_asset(
    asset_id: str,
    proceeds: Decimal = Query(Decimal("0"), description="عائد البيع إن وجد"),
    disposal_date: date = Query(...),
    user: dict = Depends(require_permission("accounts:create")),
    db: AsyncSession = Depends(get_db),
):
    """التخلص من أصل ثابت أو بيعه"""
    asset = await db.scalar(
        select(FixedAsset).where(
            FixedAsset.id == asset_id,
            FixedAsset.tenant_id == user["tenant_id"]
        )
    )
    if not asset:
        raise HTTPException(404, "الأصل غير موجود")
    if asset.status != "active":
        raise HTTPException(400, "الأصل غير نشط")

    nbv = asset.net_book_value
    gain_loss = proceeds - nbv   # ربح أو خسارة البيع

    engine = PostingEngine(db, user["tenant_id"])
    from app.accounting.engine.posting_engine import PostingLine, EntryType

    lines = [
        # إزالة الأصل
        PostingLine(
            account_code=asset.accum_dep_account_code,
            debit=asset.accumulated_depreciation,
            description=f"إزالة مجمع اهتلاك — {asset.name}",
        ),
    ]
    if proceeds > 0:
        lines.append(PostingLine(
            account_code="1120",  # البنك
            debit=proceeds,
            description=f"عائد بيع — {asset.name}",
        ))

    lines.append(PostingLine(
        account_code=asset.asset_account_code,
        credit=asset.purchase_cost,
        description=f"استبعاد أصل — {asset.name}",
    ))

    # ربح أو خسارة البيع
    if gain_loss > 0:
        lines.append(PostingLine(account_code="4230", credit=gain_loss,
                                 description=f"ربح بيع أصل — {asset.name}"))
    elif gain_loss < 0:
        lines.append(PostingLine(account_code="5190", debit=abs(gain_loss),
                                 description=f"خسارة بيع أصل — {asset.name}"))

    await engine._create_entry(
        lines=lines,
        description=f"استبعاد أصل ثابت — {asset.name}",
        entry_type=EntryType.MANUAL,
        entry_date=datetime.combine(disposal_date, datetime.min.time()),
        created_by=user["user_id"],
        auto_post=True,
    )

    asset.status = "disposed" if proceeds == 0 else "sold"
    asset.disposal_date = disposal_date
    asset.disposal_proceeds = proceeds
    await db.commit()

    return {
        "message": "تم استبعاد الأصل",
        "asset": asset.name,
        "net_book_value": float(nbv),
        "proceeds": float(proceeds),
        "gain_loss": float(gain_loss),
        "result": "ربح" if gain_loss > 0 else "خسارة" if gain_loss < 0 else "بدون ربح أو خسارة",
    }
