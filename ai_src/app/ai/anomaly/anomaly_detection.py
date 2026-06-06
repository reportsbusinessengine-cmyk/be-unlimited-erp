"""
Inventory Intelligence + Anomaly Detection
============================================
1. Inventory Prediction:
   - متى هيخلص المنتج؟
   - كمية إعادة الطلب المثلى
   - المنتجات الراكدة (Slow-moving)
   - تنبؤ طلب المخزون

2. Accounting Anomaly Detection:
   - قيود غير طبيعية
   - فواتير خارج النمط
   - خصومات مشبوهة
   - مدفوعات مكررة
   - Fraud Detection
"""

import logging
import hashlib
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
#  INVENTORY INTELLIGENCE
# ══════════════════════════════════════════════════════════

class StockStatus(str, Enum):
    HEALTHY      = "healthy"
    LOW          = "low"
    CRITICAL     = "critical"
    OUT_OF_STOCK = "out_of_stock"
    SLOW_MOVING  = "slow_moving"
    DEAD_STOCK   = "dead_stock"
    OVERSTOCKED  = "overstocked"


@dataclass
class InventoryPrediction:
    product_id: str
    product_name: str
    sku: str
    current_qty: float
    daily_consumption: float
    days_until_stockout: Optional[float]
    recommended_order_qty: float
    reorder_point: float
    status: StockStatus
    urgency: str      # high | medium | low
    estimated_stockout_date: Optional[date]
    holding_cost_daily: float
    insights: List[str] = field(default_factory=list)


class InventoryIntelligenceEngine:

    LEAD_TIME_DAYS = 5       # وقت التوريد الافتراضي
    SAFETY_STOCK_DAYS = 7    # مخزون أمان
    SLOW_MOVING_DAYS = 60    # أيام بدون حركة = بطيء
    DEAD_STOCK_DAYS = 180    # أيام بدون حركة = راكد

    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id

    async def analyze_product(
        self, db, product_id: str
    ) -> Optional[InventoryPrediction]:
        """تحليل منتج واحد"""
        try:
            from sqlalchemy import select, func
            from app.models.all_models import Product, StockItem, InvoiceLine, Invoice

            product = await db.scalar(
                select(Product).where(
                    Product.id == product_id,
                    Product.tenant_id == self.tenant_id
                )
            )
            if not product:
                return None

            # الكمية الحالية
            total_qty = await db.scalar(
                select(func.coalesce(func.sum(StockItem.quantity), 0))
                .where(StockItem.product_id == product_id, StockItem.tenant_id == self.tenant_id)
            ) or Decimal("0")

            # معدل الاستهلاك اليومي (آخر 30 يوم)
            thirty_days_ago = date.today() - timedelta(days=30)
            consumed_30 = await db.scalar(
                select(func.coalesce(func.sum(InvoiceLine.quantity), 0))
                .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
                .where(
                    InvoiceLine.product_id == product_id,
                    Invoice.tenant_id == self.tenant_id,
                    Invoice.invoice_type == "sale",
                    Invoice.issue_date >= thirty_days_ago,
                )
            ) or Decimal("0")

            daily_consumption = float(consumed_30) / 30

            # توقع نفاد المخزون
            if daily_consumption > 0:
                days_until_stockout = float(total_qty) / daily_consumption
                stockout_date = date.today() + timedelta(days=days_until_stockout)
            else:
                days_until_stockout = None
                stockout_date = None

            # نقطة إعادة الطلب
            reorder_point = daily_consumption * (self.LEAD_TIME_DAYS + self.SAFETY_STOCK_DAYS)

            # كمية الطلب المثلى (EOQ)
            annual_demand = daily_consumption * 365
            ordering_cost = 200     # جنيه لكل طلب
            holding_cost_pct = 0.25 # 25% من قيمة المخزون سنوياً
            unit_cost = float(product.cost_price or 100)
            holding_cost_unit = unit_cost * holding_cost_pct
            holding_cost_daily = unit_cost * holding_cost_pct / 365

            if annual_demand > 0 and holding_cost_unit > 0:
                eoq = ((2 * annual_demand * ordering_cost) / holding_cost_unit) ** 0.5
            else:
                eoq = max(product.reorder_level * 2, 10)

            # تحديد الحالة
            current = float(total_qty)
            if current <= 0:
                status = StockStatus.OUT_OF_STOCK
                urgency = "high"
            elif current <= reorder_point * 0.5:
                status = StockStatus.CRITICAL
                urgency = "high"
            elif current <= reorder_point:
                status = StockStatus.LOW
                urgency = "medium"
            elif daily_consumption == 0 and current > 0:
                days_no_movement = (date.today() - (thirty_days_ago)).days
                if days_no_movement > self.DEAD_STOCK_DAYS:
                    status = StockStatus.DEAD_STOCK
                    urgency = "low"
                elif days_no_movement > self.SLOW_MOVING_DAYS:
                    status = StockStatus.SLOW_MOVING
                    urgency = "low"
                else:
                    status = StockStatus.HEALTHY
                    urgency = "low"
            elif current > reorder_point * 4:
                status = StockStatus.OVERSTOCKED
                urgency = "low"
            else:
                status = StockStatus.HEALTHY
                urgency = "low"

            # Insights
            insights = []
            if days_until_stockout and days_until_stockout <= 7:
                insights.append(f"🔴 سينفد المخزون خلال {days_until_stockout:.0f} أيام — اطلب على الفور")
            elif days_until_stockout and days_until_stockout <= 14:
                insights.append(f"🟡 سينفد خلال {days_until_stockout:.0f} يوم — ابدأ إجراءات الطلب")
            if status == StockStatus.SLOW_MOVING:
                insights.append("🐌 حركة بطيئة — فكر في تخفيض أو عروض ترويجية")
            if status == StockStatus.OVERSTOCKED:
                excess = current - reorder_point * 2
                insights.append(f"📦 فائض {excess:.0f} وحدة — يكلف {excess * holding_cost_daily:.2f} جنيه/يوم تخزين")

            return InventoryPrediction(
                product_id=product_id,
                product_name=product.name,
                sku=product.sku,
                current_qty=current,
                daily_consumption=round(daily_consumption, 2),
                days_until_stockout=round(days_until_stockout, 1) if days_until_stockout else None,
                recommended_order_qty=round(eoq),
                reorder_point=round(reorder_point, 1),
                status=status,
                urgency=urgency,
                estimated_stockout_date=stockout_date,
                holding_cost_daily=round(holding_cost_daily, 2),
                insights=insights,
            )
        except Exception as e:
            logger.error(f"Inventory analysis error: {e}")
            return None

    async def get_reorder_suggestions(self, db) -> List[Dict]:
        """قائمة بالمنتجات التي تحتاج إعادة طلب"""
        try:
            from sqlalchemy import select
            from app.models.all_models import Product

            products = await db.scalars(
                select(Product).where(
                    Product.tenant_id == self.tenant_id,
                    Product.is_active == True,
                )
            )
            suggestions = []
            for product in products.all():
                pred = await self.analyze_product(db, product.id)
                if pred and pred.status in (
                    StockStatus.CRITICAL, StockStatus.OUT_OF_STOCK,
                    StockStatus.LOW
                ):
                    suggestions.append({
                        "product_id": pred.product_id,
                        "product_name": pred.product_name,
                        "sku": pred.sku,
                        "current_qty": pred.current_qty,
                        "days_until_stockout": pred.days_until_stockout,
                        "recommended_qty": pred.recommended_order_qty,
                        "status": pred.status,
                        "urgency": pred.urgency,
                        "stockout_date": str(pred.estimated_stockout_date) if pred.estimated_stockout_date else None,
                        "insights": pred.insights,
                    })

            return sorted(suggestions, key=lambda x: (
                {"high": 0, "medium": 1, "low": 2}[x["urgency"]],
                x["days_until_stockout"] or 999,
            ))
        except Exception as e:
            logger.error(f"Reorder suggestions error: {e}")
            return []

    async def slow_moving_report(self, db, days_threshold: int = 60) -> List[Dict]:
        """تقرير المنتجات الراكدة والبطيئة"""
        try:
            from sqlalchemy import select, func
            from app.models.all_models import Product, StockItem, InvoiceLine, Invoice

            cutoff = date.today() - timedelta(days=days_threshold)
            products = await db.scalars(
                select(Product).where(
                    Product.tenant_id == self.tenant_id,
                    Product.is_active == True,
                )
            )
            slow = []
            for product in products.all():
                # هل تم بيعه في الفترة؟
                recent_sales = await db.scalar(
                    select(func.coalesce(func.sum(InvoiceLine.quantity), 0))
                    .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
                    .where(
                        InvoiceLine.product_id == product.id,
                        Invoice.tenant_id == self.tenant_id,
                        Invoice.invoice_type == "sale",
                        Invoice.issue_date >= cutoff,
                    )
                ) or 0

                if float(recent_sales) < 1:
                    current_qty = await db.scalar(
                        select(func.coalesce(func.sum(StockItem.quantity), 0))
                        .where(StockItem.product_id == product.id, StockItem.tenant_id == self.tenant_id)
                    ) or 0

                    if float(current_qty) > 0:
                        value = float(current_qty) * float(product.cost_price or 0)
                        slow.append({
                            "sku": product.sku,
                            "name": product.name,
                            "current_qty": float(current_qty),
                            "stock_value": round(value, 2),
                            "days_no_movement": days_threshold,
                            "recommendation": "تخفيض سعر أو عرض ترويجي أو إرجاع للمورد",
                        })

            return sorted(slow, key=lambda x: x["stock_value"], reverse=True)
        except Exception as e:
            logger.error(f"Slow moving report error: {e}")
            return []


# ══════════════════════════════════════════════════════════
#  ACCOUNTING ANOMALY DETECTION
# ══════════════════════════════════════════════════════════

class AnomalyType(str, Enum):
    UNUSUAL_AMOUNT       = "unusual_amount"
    DUPLICATE_PAYMENT    = "duplicate_payment"
    ROUND_NUMBER         = "round_number"
    UNUSUAL_TIMING       = "unusual_timing"
    EXCESSIVE_DISCOUNT   = "excessive_discount"
    MISSING_REFERENCE    = "missing_reference"
    UNUSUAL_ACCOUNT      = "unusual_account"
    EXPENSE_SPIKE        = "expense_spike"
    FRAUD_RISK           = "fraud_risk"
    SEQUENTIAL_INVOICES  = "sequential_invoices"


@dataclass
class Anomaly:
    anomaly_type: AnomalyType
    severity: str           # critical | high | medium | low
    entity_type: str        # Invoice | JournalEntry | Payment
    entity_id: str
    entity_ref: str         # رقم الفاتورة / القيد
    description: str
    amount: Optional[float]
    z_score: Optional[float]     # الانحراف المعياري
    recommendation: str
    detected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class AccountingAnomalyDetector:
    """
    كاشف الشذوذ المحاسبي
    يستخدم Statistical Methods + Rule-based Detection
    """

    # عتبات الكشف
    Z_SCORE_THRESHOLD = 3.0      # أكثر من 3 انحرافات معيارية = شاذ
    DISCOUNT_MAX_PCT  = 25.0     # خصم أعلى من 25% مشبوه
    ROUND_AMOUNT_MIN  = 10000    # مبالغ مدورة كبيرة مشبوهة
    DUPLICATE_WINDOW_DAYS = 3    # فواتير متكررة في 3 أيام

    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id

    async def detect_all(self, db, days: int = 30) -> List[Anomaly]:
        """تشغيل كل فحوصات الكشف"""
        anomalies = []

        checks = [
            self._check_unusual_invoice_amounts(db, days),
            self._check_duplicate_payments(db, days),
            self._check_excessive_discounts(db, days),
            self._check_unusual_timing(db, days),
            self._check_expense_spikes(db, days),
            self._check_round_numbers(db, days),
        ]

        import asyncio
        results = await asyncio.gather(*checks, return_exceptions=True)
        for result in results:
            if isinstance(result, list):
                anomalies.extend(result)

        # ترتيب حسب الأولوية
        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        anomalies.sort(key=lambda a: (severity_order.get(a.severity, 4), a.detected_at), reverse=False)

        return anomalies

    async def _check_unusual_invoice_amounts(self, db, days: int) -> List[Anomaly]:
        """فواتير بمبالغ غير عادية (Z-Score)"""
        anomalies = []
        try:
            from sqlalchemy import select
            from app.models.all_models import Invoice

            cutoff = date.today() - timedelta(days=days * 3)  # تاريخ أطول للـ baseline
            result = await db.scalars(
                select(Invoice).where(
                    Invoice.tenant_id == self.tenant_id,
                    Invoice.invoice_type == "sale",
                    Invoice.issue_date >= cutoff,
                ).order_by(Invoice.issue_date)
            )
            invoices = result.all()
            if len(invoices) < 10:
                return []

            amounts = [float(inv.total) for inv in invoices]
            mean_amount = np.mean(amounts)
            std_amount = np.std(amounts)

            if std_amount == 0:
                return []

            # فحص آخر `days` يوم فقط
            recent_cutoff = date.today() - timedelta(days=days)
            recent_invoices = [inv for inv in invoices if inv.issue_date >= recent_cutoff]

            for inv in recent_invoices:
                z = abs(float(inv.total) - mean_amount) / std_amount
                if z >= self.Z_SCORE_THRESHOLD:
                    severity = "critical" if z >= 5 else "high" if z >= 4 else "medium"
                    anomalies.append(Anomaly(
                        anomaly_type=AnomalyType.UNUSUAL_AMOUNT,
                        severity=severity,
                        entity_type="Invoice",
                        entity_id=inv.id,
                        entity_ref=inv.invoice_number,
                        description=f"مبلغ الفاتورة {float(inv.total):,.2f} جنيه يبعد {z:.1f} انحراف معياري عن المتوسط ({mean_amount:,.2f} جنيه)",
                        amount=float(inv.total),
                        z_score=round(z, 2),
                        recommendation="راجع تفاصيل الفاتورة وتحقق من موافقة المسؤول",
                    ))
        except Exception as e:
            logger.error(f"Unusual amounts check: {e}")
        return anomalies

    async def _check_duplicate_payments(self, db, days: int) -> List[Anomaly]:
        """مدفوعات مكررة — نفس المبلغ لنفس الطرف في نفس الفترة"""
        anomalies = []
        try:
            from sqlalchemy import select
            from app.models.all_models import Invoice

            cutoff = date.today() - timedelta(days=days)
            result = await db.scalars(
                select(Invoice).where(
                    Invoice.tenant_id == self.tenant_id,
                    Invoice.invoice_type.in_(["sale", "purchase"]),
                    Invoice.issue_date >= cutoff,
                )
            )
            invoices = result.all()

            # فحص التكرار
            seen: Dict[str, List] = {}
            for inv in invoices:
                key = f"{inv.party_id}:{float(inv.total):.2f}"
                seen.setdefault(key, []).append(inv)

            for key, group in seen.items():
                if len(group) > 1:
                    # تحقق إذا كانت في نفس الـ 3 أيام
                    dates = sorted([inv.issue_date for inv in group])
                    if (dates[-1] - dates[0]).days <= self.DUPLICATE_WINDOW_DAYS:
                        for inv in group[1:]:  # الأول مقبول، الباقي مشبوه
                            anomalies.append(Anomaly(
                                anomaly_type=AnomalyType.DUPLICATE_PAYMENT,
                                severity="high",
                                entity_type="Invoice",
                                entity_id=inv.id,
                                entity_ref=inv.invoice_number,
                                description=f"دفع محتمل مكرر: {float(inv.total):,.2f} جنيه لنفس الطرف خلال {self.DUPLICATE_WINDOW_DAYS} أيام",
                                amount=float(inv.total),
                                z_score=None,
                                recommendation="تحقق من عدم تكرار الدفع — قد يكون خطأ أو fraud",
                            ))
        except Exception as e:
            logger.error(f"Duplicate payments check: {e}")
        return anomalies

    async def _check_excessive_discounts(self, db, days: int) -> List[Anomaly]:
        """خصومات مفرطة"""
        anomalies = []
        try:
            from sqlalchemy import select
            from app.models.all_models import InvoiceLine, Invoice

            cutoff = date.today() - timedelta(days=days)
            result = await db.scalars(
                select(InvoiceLine, Invoice)
                .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
                .where(
                    Invoice.tenant_id == self.tenant_id,
                    Invoice.issue_date >= cutoff,
                    InvoiceLine.discount_pct > self.DISCOUNT_MAX_PCT,
                )
            )
            rows = result.all()
            for row in rows:
                line = row[0] if isinstance(row, tuple) else row
                anomalies.append(Anomaly(
                    anomaly_type=AnomalyType.EXCESSIVE_DISCOUNT,
                    severity="medium",
                    entity_type="InvoiceLine",
                    entity_id=line.id,
                    entity_ref=f"سطر فاتورة: {line.description[:50]}",
                    description=f"خصم {float(line.discount_pct):.1f}٪ يتجاوز الحد المسموح ({self.DISCOUNT_MAX_PCT}٪)",
                    amount=float(line.unit_price * line.quantity * line.discount_pct / 100),
                    z_score=None,
                    recommendation="تحقق من موافقة مدير المبيعات على هذا الخصم",
                ))
        except Exception as e:
            logger.error(f"Excessive discounts check: {e}")
        return anomalies

    async def _check_unusual_timing(self, db, days: int) -> List[Anomaly]:
        """معاملات في أوقات غير معتادة (بعد منتصف الليل، عطل رسمية)"""
        anomalies = []
        try:
            from sqlalchemy import select
            from app.models.accounting_models import JournalEntry

            cutoff = datetime.now(timezone.utc) - timedelta(days=days)
            result = await db.scalars(
                select(JournalEntry).where(
                    JournalEntry.tenant_id == self.tenant_id,
                    JournalEntry.status == "posted",
                    JournalEntry.created_at >= cutoff,
                )
            )
            entries = result.all()

            for entry in entries:
                if entry.created_at:
                    hour = entry.created_at.hour
                    # قيود بين 1 صباحاً و5 صباحاً مشبوهة
                    if 1 <= hour <= 5:
                        anomalies.append(Anomaly(
                            anomaly_type=AnomalyType.UNUSUAL_TIMING,
                            severity="medium",
                            entity_type="JournalEntry",
                            entity_id=entry.id,
                            entity_ref=entry.entry_number,
                            description=f"قيد {entry.entry_number} تم إنشاؤه الساعة {hour}:00 صباحاً (وقت غير معتاد)",
                            amount=float(entry.total_debit),
                            z_score=None,
                            recommendation="تحقق من هوية المستخدم الذي أنشأ هذا القيد",
                        ))
        except Exception as e:
            logger.error(f"Unusual timing check: {e}")
        return anomalies

    async def _check_expense_spikes(self, db, days: int) -> List[Anomaly]:
        """ارتفاع حاد في المصروفات مقارنة بالمتوسط التاريخي"""
        anomalies = []
        try:
            from sqlalchemy import select, func
            from app.models.accounting_models import Account, JournalLine, JournalEntry

            # احسب مصروفات آخر أسبوع
            week_start = datetime.now(timezone.utc) - timedelta(days=7)
            prev_weeks_start = week_start - timedelta(days=42)  # 6 أسابيع سابقة

            expense_accounts = await db.scalars(
                select(Account).where(
                    Account.tenant_id == self.tenant_id,
                    Account.account_type == "expense",
                    Account.is_posting == True,
                    Account.level == 3,
                )
            )

            for account in expense_accounts.all():
                # المصروف الأسبوع الحالي
                current_week = await db.scalar(
                    select(func.coalesce(func.sum(JournalLine.debit_amount), 0))
                    .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
                    .where(
                        JournalLine.account_id == account.id,
                        JournalLine.tenant_id == self.tenant_id,
                        JournalEntry.status == "posted",
                        JournalEntry.entry_date >= week_start,
                    )
                ) or Decimal("0")

                # متوسط المصروف الأسابيع الـ 6 السابقة
                historical = await db.scalar(
                    select(func.coalesce(func.sum(JournalLine.debit_amount), 0))
                    .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
                    .where(
                        JournalLine.account_id == account.id,
                        JournalLine.tenant_id == self.tenant_id,
                        JournalEntry.status == "posted",
                        JournalEntry.entry_date >= prev_weeks_start,
                        JournalEntry.entry_date < week_start,
                    )
                ) or Decimal("0")

                historical_weekly_avg = float(historical) / 6 if float(historical) > 0 else 0

                if historical_weekly_avg > 1000 and float(current_week) > 0:
                    ratio = float(current_week) / historical_weekly_avg
                    if ratio >= 3.0:   # 3× أو أكثر = شاذ
                        severity = "critical" if ratio >= 5 else "high"
                        anomalies.append(Anomaly(
                            anomaly_type=AnomalyType.EXPENSE_SPIKE,
                            severity=severity,
                            entity_type="Account",
                            entity_id=account.id,
                            entity_ref=f"{account.code} — {account.name_ar}",
                            description=f"ارتفاع {(ratio-1)*100:.0f}٪ في '{account.name_ar}': {float(current_week):,.0f} جنيه هذا الأسبوع مقابل متوسط {historical_weekly_avg:,.0f} جنيه/أسبوع",
                            amount=float(current_week),
                            z_score=round(ratio, 2),
                            recommendation=f"راجع قيود حساب {account.code} هذا الأسبوع — ارتفاع {ratio:.1f}× غير معتاد",
                        ))
        except Exception as e:
            logger.error(f"Expense spikes check: {e}")
        return anomalies

    async def _check_round_numbers(self, db, days: int) -> List[Anomaly]:
        """مبالغ مدورة كبيرة (10,000 / 50,000 / 100,000) — قد تكون مشبوهة"""
        anomalies = []
        try:
            from sqlalchemy import select
            from app.models.all_models import Invoice

            cutoff = date.today() - timedelta(days=days)
            result = await db.scalars(
                select(Invoice).where(
                    Invoice.tenant_id == self.tenant_id,
                    Invoice.issue_date >= cutoff,
                )
            )
            for inv in result.all():
                total = float(inv.total)
                if total >= self.ROUND_AMOUNT_MIN and total % 10000 == 0:
                    anomalies.append(Anomaly(
                        anomaly_type=AnomalyType.ROUND_NUMBER,
                        severity="low",
                        entity_type="Invoice",
                        entity_id=inv.id,
                        entity_ref=inv.invoice_number,
                        description=f"مبلغ مدور {total:,.0f} جنيه — قد يكون تقريباً بدلاً من القيمة الفعلية",
                        amount=total,
                        z_score=None,
                        recommendation="تحقق من صحة حساب المبلغ",
                    ))
        except Exception as e:
            logger.error(f"Round numbers check: {e}")
        return anomalies


# ══════════════════════════════════════════════════════════
#  API ENDPOINTS
# ══════════════════════════════════════════════════════════

from fastapi import APIRouter, Depends, Query
from app.db.session import get_db
from app.core.permissions import require_permission
from sqlalchemy.ext.asyncio import AsyncSession

inventory_router = APIRouter(prefix="/ai/inventory", tags=["AI — Inventory Intelligence"])
anomaly_router   = APIRouter(prefix="/ai/anomaly",   tags=["AI — Anomaly Detection"])


# ── Inventory ──────────────────────────────────────────────

@inventory_router.get("/reorder-suggestions")
async def reorder_suggestions(
    user: dict = Depends(require_permission("warehouse:read")),
    db: AsyncSession = Depends(get_db),
):
    """قائمة بالمنتجات التي تحتاج إعادة طلب فوراً"""
    engine = InventoryIntelligenceEngine(user["tenant_id"])
    suggestions = await engine.get_reorder_suggestions(db)
    urgent = [s for s in suggestions if s["urgency"] == "high"]
    return {
        "total_need_reorder": len(suggestions),
        "urgent": len(urgent),
        "suggestions": suggestions,
        "summary": f"يوجد {len(suggestions)} منتج يحتاج إعادة طلب، منهم {len(urgent)} عاجل",
    }


@inventory_router.get("/product/{product_id}/analysis")
async def product_analysis(
    product_id: str,
    user: dict = Depends(require_permission("warehouse:read")),
    db: AsyncSession = Depends(get_db),
):
    """تحليل تفصيلي لمنتج واحد"""
    engine = InventoryIntelligenceEngine(user["tenant_id"])
    pred = await engine.analyze_product(db, product_id)
    if not pred:
        from fastapi import HTTPException
        raise HTTPException(404, "المنتج غير موجود")
    return {
        "product": {"id": pred.product_id, "name": pred.product_name, "sku": pred.sku},
        "current_qty": pred.current_qty,
        "daily_consumption": pred.daily_consumption,
        "days_until_stockout": pred.days_until_stockout,
        "stockout_date": str(pred.estimated_stockout_date) if pred.estimated_stockout_date else None,
        "recommended_order_qty": pred.recommended_order_qty,
        "reorder_point": pred.reorder_point,
        "status": pred.status,
        "urgency": pred.urgency,
        "holding_cost_daily": pred.holding_cost_daily,
        "insights": pred.insights,
    }


@inventory_router.get("/slow-moving")
async def slow_moving_report(
    days: int = Query(60, ge=30, le=365),
    user: dict = Depends(require_permission("warehouse:read")),
    db: AsyncSession = Depends(get_db),
):
    """تقرير المنتجات الراكدة والبطيئة"""
    engine = InventoryIntelligenceEngine(user["tenant_id"])
    report = await engine.slow_moving_report(db, days)
    total_value = sum(r["stock_value"] for r in report)
    return {
        "days_threshold": days,
        "slow_moving_count": len(report),
        "total_dead_stock_value": round(total_value, 2),
        "products": report,
        "recommendation": f"يوجد {len(report)} منتج بلا حركة تقدر قيمته بـ {total_value:,.0f} جنيه",
    }


# ── Anomaly Detection ──────────────────────────────────────

@anomaly_router.get("/scan")
async def anomaly_scan(
    days: int = Query(30, ge=7, le=90),
    severity: Optional[str] = Query(None, description="critical | high | medium | low"),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """فحص شامل للشذوذ المحاسبي"""
    detector = AccountingAnomalyDetector(user["tenant_id"])
    anomalies = await detector.detect_all(db, days)

    if severity:
        anomalies = [a for a in anomalies if a.severity == severity]

    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for a in anomalies:
        counts[a.severity] = counts.get(a.severity, 0) + 1

    return {
        "scan_period_days": days,
        "total_anomalies": len(anomalies),
        "by_severity": counts,
        "risk_level": (
            "critical" if counts["critical"] > 0 else
            "high"     if counts["high"] > 2 else
            "medium"   if counts["medium"] > 5 else
            "low"
        ),
        "anomalies": [
            {
                "type": a.anomaly_type,
                "severity": a.severity,
                "entity": f"{a.entity_type}: {a.entity_ref}",
                "description": a.description,
                "amount": a.amount,
                "z_score": a.z_score,
                "recommendation": a.recommendation,
                "detected_at": a.detected_at.isoformat(),
            }
            for a in anomalies
        ],
    }


@anomaly_router.get("/expense-analysis")
async def expense_analysis(
    days: int = Query(30, ge=7, le=180),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """تحليل نمط المصروفات وكشف الارتفاعات الحادة"""
    detector = AccountingAnomalyDetector(user["tenant_id"])
    spikes = await detector._check_expense_spikes(db, days)
    return {
        "days_analyzed": days,
        "spikes_found": len(spikes),
        "spikes": [
            {
                "account": a.entity_ref,
                "description": a.description,
                "amount": a.amount,
                "spike_ratio": a.z_score,
                "severity": a.severity,
                "recommendation": a.recommendation,
            }
            for a in spikes
        ],
    }
