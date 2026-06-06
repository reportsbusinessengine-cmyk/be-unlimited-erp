"""
Background Workers — Celery Tasks
===================================
المهام المجدولة والأعمال في الـ Background:

1. كل دقيقة    → فحص الـ GPS وتحديث Fleet
2. كل 5 دقائق  → تحديث KPIs وإرسالها للـ Dashboards
3. كل ساعة     → فحص المخزون الحرج
4. كل يوم      → فحص الفواتير المتأخرة + إرسال تذكيرات
5. كل يوم 00:00→ تشغيل الاهتلاك الشهري (أول اليوم)
6. كل شهر      → إنشاء إقرار ض.ق.م
7. كل شهر      → تذكير تجديد الاشتراك
"""

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Optional

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings
from app.events.event_bus import Events, publish_event, EventBus, Event, EventType, EventSeverity

logger = logging.getLogger(__name__)

# ── Celery App ──────────────────────────────────────────────
celery_app = Celery(
    "be_unlimited_workers",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Africa/Cairo",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        # كل 5 دقائق — تحديث KPIs
        "update-all-kpis": {
            "task": "app.workers.background_workers.update_kpis_all_tenants",
            "schedule": crontab(minute="*/5"),
        },
        # كل ساعة — فحص المخزون
        "check-stock-alerts": {
            "task": "app.workers.background_workers.check_stock_alerts",
            "schedule": crontab(minute="0"),
        },
        # كل يوم الساعة 8 صباحاً
        "check-overdue-invoices": {
            "task": "app.workers.background_workers.check_overdue_invoices",
            "schedule": crontab(hour="8", minute="0"),
        },
        # كل يوم الساعة 9 — فحص الاشتراكات
        "check-subscriptions": {
            "task": "app.workers.background_workers.check_subscriptions",
            "schedule": crontab(hour="9", minute="0"),
        },
        # أول كل شهر الساعة 1 صباحاً — اهتلاك
        "monthly-depreciation": {
            "task": "app.workers.background_workers.run_monthly_depreciation",
            "schedule": crontab(day_of_month="1", hour="1", minute="0"),
        },
        # 10 من كل شهر — تذكير ض.ق.م
        "vat-return-reminder": {
            "task": "app.workers.background_workers.vat_return_reminder",
            "schedule": crontab(day_of_month="10", hour="9", minute="0"),
        },
        # كل دقيقة — فحص Approvals المنتهية
        "expire-approvals": {
            "task": "app.workers.background_workers.expire_pending_approvals",
            "schedule": crontab(minute="*/1"),
        },
        # كل 30 دقيقة — fleet maintenance check
        "fleet-maintenance-check": {
            "task": "app.workers.background_workers.check_fleet_maintenance",
            "schedule": crontab(minute="*/30"),
        },
    },
)


def run_async(coro):
    """تشغيل async function من Celery"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


async def get_db_and_bus():
    from app.db.session import AsyncSessionLocal
    bus = EventBus(settings.REDIS_URL)
    await bus.connect()
    db = AsyncSessionLocal()
    return db, bus


# ══════════════════════════════════════════════════════════
#  TASK 1 — تحديث KPIs كل 5 دقائق
# ══════════════════════════════════════════════════════════

@celery_app.task(name="app.workers.background_workers.update_kpis_all_tenants")
def update_kpis_all_tenants():
    """تحديث KPIs لكل الـ tenants وإرسالها عبر WebSocket"""
    run_async(_update_kpis_all_tenants())


async def _update_kpis_all_tenants():
    db, bus = await get_db_and_bus()
    try:
        from sqlalchemy import select, func
        from app.models.all_models import Tenant, Invoice
        from app.websocket.manager import ws_manager

        tenants_result = await db.scalars(
            select(Tenant).where(Tenant.is_active == True)
        )
        tenants = tenants_result.all()

        for tenant in tenants:
            tid = tenant.id
            if ws_manager.tenant_connection_count(tid) == 0:
                continue  # لا أحد متصل → تخطي

            today = datetime.now(timezone.utc).date()
            month_start = today.replace(day=1)

            revenue_month = await db.scalar(
                select(func.coalesce(func.sum(Invoice.total), 0)).where(
                    Invoice.tenant_id == tid,
                    Invoice.invoice_type == "sale",
                    Invoice.issue_date >= month_start,
                    Invoice.status.in_(["issued", "paid"]),
                )
            ) or 0

            invoices_today = await db.scalar(
                select(func.count()).where(
                    Invoice.tenant_id == tid,
                    Invoice.issue_date == today,
                )
            ) or 0

            kpis = {
                "revenue_month": float(revenue_month),
                "invoices_today": invoices_today,
                "last_updated": datetime.now(timezone.utc).isoformat(),
            }

            await ws_manager.broadcast_kpi(tid, kpis)
            logger.debug(f"KPIs updated for tenant {tid}")

    except Exception as e:
        logger.error(f"KPI update error: {e}")
    finally:
        await db.close()
        await bus.disconnect()


# ══════════════════════════════════════════════════════════
#  TASK 2 — فحص المخزون الحرج كل ساعة
# ══════════════════════════════════════════════════════════

@celery_app.task(name="app.workers.background_workers.check_stock_alerts")
def check_stock_alerts():
    run_async(_check_stock_alerts())


async def _check_stock_alerts():
    db, bus = await get_db_and_bus()
    try:
        from sqlalchemy import select, func
        from app.models.all_models import Product, StockItem, Tenant

        tenants = await db.scalars(select(Tenant).where(Tenant.is_active == True))

        for tenant in tenants.all():
            tid = tenant.id
            products = await db.scalars(
                select(Product).where(Product.tenant_id == tid, Product.is_active == True)
            )
            for product in products.all():
                total_qty = await db.scalar(
                    select(func.coalesce(func.sum(StockItem.quantity), 0))
                    .where(StockItem.product_id == product.id, StockItem.tenant_id == tid)
                ) or Decimal("0")

                if total_qty <= 0:
                    event = Events.stock_critical(
                        tenant_id=tid,
                        product_name=product.name,
                        sku=product.sku,
                        qty=float(total_qty),
                        reorder_level=product.reorder_level,
                        warehouse="الكل",
                    )
                    await bus.publish(event)

                elif total_qty <= product.reorder_level:
                    event = Event(
                        event_type=EventType.STOCK_WARNING,
                        tenant_id=tid,
                        module="warehouse",
                        severity=EventSeverity.WARNING,
                        title=f"مخزون منخفض — {product.sku}",
                        message=f"الصنف '{product.name}' — الكمية {float(total_qty)} (الحد {product.reorder_level})",
                        icon="🟡",
                        payload={
                            "sku": product.sku,
                            "name": product.name,
                            "qty": float(total_qty),
                            "reorder": product.reorder_level,
                        },
                        target_roles=["admin", "warehouse_mgr", "manager"],
                    )
                    await bus.publish(event)

    except Exception as e:
        logger.error(f"Stock check error: {e}")
    finally:
        await db.close()
        await bus.disconnect()


# ══════════════════════════════════════════════════════════
#  TASK 3 — فحص الفواتير المتأخرة يومياً
# ══════════════════════════════════════════════════════════

@celery_app.task(name="app.workers.background_workers.check_overdue_invoices")
def check_overdue_invoices():
    run_async(_check_overdue_invoices())


async def _check_overdue_invoices():
    db, bus = await get_db_and_bus()
    try:
        from sqlalchemy import select
        from app.models.all_models import Invoice, Party, Tenant

        today = datetime.now(timezone.utc).date()
        tenants = await db.scalars(select(Tenant).where(Tenant.is_active == True))

        for tenant in tenants.all():
            tid = tenant.id
            overdue = await db.scalars(
                select(Invoice).where(
                    Invoice.tenant_id == tid,
                    Invoice.invoice_type == "sale",
                    Invoice.status == "issued",
                    Invoice.due_date < today,
                )
            )
            for inv in overdue.all():
                days_late = (today - inv.due_date).days
                outstanding = inv.total - inv.paid_amount
                party = await db.get(Party, inv.party_id)

                event = Event(
                    event_type=EventType.INVOICE_OVERDUE,
                    tenant_id=tid,
                    module="accounting",
                    severity=EventSeverity.ERROR if days_late > 30 else EventSeverity.WARNING,
                    title=f"فاتورة متأخرة — {inv.invoice_number}",
                    message=f"متأخرة {days_late} يوم — {float(outstanding):,.2f} جنيه — {party.name if party else 'عميل'}",
                    icon="🔴",
                    payload={
                        "invoice_id": inv.id,
                        "invoice_number": inv.invoice_number,
                        "days_late": days_late,
                        "outstanding": float(outstanding),
                        "customer": party.name if party else "",
                    },
                    target_roles=["admin", "accountant", "manager"],
                )
                await bus.publish(event)

        logger.info("Overdue invoices check completed")
    except Exception as e:
        logger.error(f"Overdue check error: {e}")
    finally:
        await db.close()
        await bus.disconnect()


# ══════════════════════════════════════════════════════════
#  TASK 4 — فحص الاشتراكات المنتهية
# ══════════════════════════════════════════════════════════

@celery_app.task(name="app.workers.background_workers.check_subscriptions")
def check_subscriptions():
    run_async(_check_subscriptions())


async def _check_subscriptions():
    db, bus = await get_db_and_bus()
    try:
        from sqlalchemy import select
        from app.models.all_models import Tenant

        now = datetime.now(timezone.utc)
        warning_thresholds = [30, 14, 7, 3, 1]   # أيام

        tenants = await db.scalars(
            select(Tenant).where(
                Tenant.is_active == True,
                Tenant.subscription_ends_at.isnot(None),
            )
        )
        for tenant in tenants.all():
            days_left = (tenant.subscription_ends_at - now).days
            if days_left in warning_thresholds:
                event = Event(
                    event_type=EventType.SUBSCRIPTION_EXPIRING,
                    tenant_id=tenant.id,
                    module="system",
                    severity=EventSeverity.CRITICAL if days_left <= 3 else EventSeverity.WARNING,
                    title=f"اشتراكك ينتهي خلال {days_left} {'يوم' if days_left > 1 else 'يوم واحد'}",
                    message=f"يرجى تجديد اشتراك {tenant.plan} لتجنب انقطاع الخدمة",
                    icon="⚠️",
                    payload={
                        "tenant_id": tenant.id,
                        "plan": tenant.plan,
                        "days_left": days_left,
                        "ends_at": tenant.subscription_ends_at.isoformat(),
                    },
                    target_roles=["admin"],
                )
                await bus.publish(event)

        logger.info("Subscription check completed")
    except Exception as e:
        logger.error(f"Subscription check error: {e}")
    finally:
        await db.close()
        await bus.disconnect()


# ══════════════════════════════════════════════════════════
#  TASK 5 — اهتلاك شهري تلقائي
# ══════════════════════════════════════════════════════════

@celery_app.task(name="app.workers.background_workers.run_monthly_depreciation")
def run_monthly_depreciation():
    run_async(_run_monthly_depreciation())


async def _run_monthly_depreciation():
    db, bus = await get_db_and_bus()
    try:
        from sqlalchemy import select
        from app.models.all_models import Tenant
        from app.accounting.engine.fixed_assets import FixedAsset
        from app.accounting.engine.posting_engine import PostingEngine

        now = datetime.now(timezone.utc)
        month_name = now.strftime("%B %Y")
        tenants = await db.scalars(select(Tenant).where(Tenant.is_active == True))

        for tenant in tenants.all():
            tid = tenant.id
            assets = await db.scalars(
                select(FixedAsset).where(
                    FixedAsset.tenant_id == tid,
                    FixedAsset.status == "active",
                )
            )
            engine = PostingEngine(db, tid)
            total_dep = Decimal("0")
            count = 0

            for asset in assets.all():
                if asset.monthly_depreciation <= 0:
                    continue
                remaining = asset.depreciable_amount - asset.accumulated_depreciation
                if remaining <= 0:
                    continue

                dep = min(asset.monthly_depreciation, remaining)
                await engine.post_depreciation(
                    asset_name=asset.name,
                    asset_type=asset.asset_type,
                    amount=dep,
                    entry_date=now,
                )
                asset.accumulated_depreciation += dep
                total_dep += dep
                count += 1

            await db.commit()

            if count > 0:
                event = Event(
                    event_type=EventType.SYSTEM_ALERT,
                    tenant_id=tid,
                    module="accounting",
                    severity=EventSeverity.INFO,
                    title="اهتلاك شهري مكتمل",
                    message=f"تم ترحيل اهتلاك {count} أصل — إجمالي {float(total_dep):,.2f} جنيه",
                    icon="🏢",
                    payload={"month": month_name, "assets_count": count, "total": float(total_dep)},
                    target_roles=["admin", "accountant"],
                )
                await bus.publish(event)

        logger.info(f"Monthly depreciation completed for {month_name}")
    except Exception as e:
        logger.error(f"Monthly depreciation error: {e}")
    finally:
        await db.close()
        await bus.disconnect()


# ══════════════════════════════════════════════════════════
#  TASK 6 — تذكير ض.ق.م
# ══════════════════════════════════════════════════════════

@celery_app.task(name="app.workers.background_workers.vat_return_reminder")
def vat_return_reminder():
    run_async(_vat_return_reminder())


async def _vat_return_reminder():
    db, bus = await get_db_and_bus()
    try:
        from sqlalchemy import select
        from app.models.all_models import Tenant

        now = datetime.now(timezone.utc)
        deadline = f"15 {['يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'][now.month-1]} {now.year}"

        tenants = await db.scalars(select(Tenant).where(Tenant.is_active == True))
        for tenant in tenants.all():
            event = Events.vat_return_due(
                tenant_id=tenant.id,
                period=f"{now.year}-{now.month:02d}",
                amount_due=0,
                deadline=deadline,
            )
            await bus.publish(event)

    except Exception as e:
        logger.error(f"VAT reminder error: {e}")
    finally:
        await db.close()
        await bus.disconnect()


# ══════════════════════════════════════════════════════════
#  TASK 7 — انتهاء مهلة الموافقات
# ══════════════════════════════════════════════════════════

@celery_app.task(name="app.workers.background_workers.expire_pending_approvals")
def expire_pending_approvals():
    run_async(_expire_pending_approvals())


async def _expire_pending_approvals():
    db, bus = await get_db_and_bus()
    try:
        from sqlalchemy import select
        from app.workers.approval_engine import ApprovalRequest, ApprovalStatus

        now = datetime.now(timezone.utc)
        expired = await db.scalars(
            select(ApprovalRequest).where(
                ApprovalRequest.status == ApprovalStatus.PENDING,
                ApprovalRequest.expires_at < now,
            )
        )
        count = 0
        for req in expired.all():
            req.status = ApprovalStatus.EXPIRED
            req.completed_at = now
            count += 1
            event = Event(
                event_type=EventType.APPROVAL_ESCALATED,
                tenant_id=req.tenant_id,
                module="approvals",
                severity=EventSeverity.ERROR,
                title=f"موافقة انتهت مهلتها — {req.document_number}",
                message=f"لم يتم اتخاذ قرار في الوقت المحدد",
                icon="⏰",
                payload={"request_id": req.id, "document": req.document_number},
                target_roles=["admin"],
            )
            await bus.publish(event)

        if count: await db.commit()
        if count: logger.info(f"Expired {count} approval requests")

    except Exception as e:
        logger.error(f"Expire approvals error: {e}")
    finally:
        await db.close()
        await bus.disconnect()


# ══════════════════════════════════════════════════════════
#  TASK 8 — فحص صيانة الأسطول
# ══════════════════════════════════════════════════════════

@celery_app.task(name="app.workers.background_workers.check_fleet_maintenance")
def check_fleet_maintenance():
    run_async(_check_fleet_maintenance())


async def _check_fleet_maintenance():
    db, bus = await get_db_and_bus()
    try:
        from sqlalchemy import select
        from app.models.all_models import Vehicle

        today = datetime.now(timezone.utc).date()
        threshold = today + timedelta(days=7)

        vehicles = await db.scalars(
            select(Vehicle).where(
                Vehicle.next_maintenance.isnot(None),
                Vehicle.next_maintenance <= threshold,
                Vehicle.status != "maintenance",
            )
        )
        for v in vehicles.all():
            days = (v.next_maintenance - today).days
            event = Event(
                event_type=EventType.MAINTENANCE_DUE,
                tenant_id=v.tenant_id,
                module="fleet",
                severity=EventSeverity.WARNING if days > 0 else EventSeverity.ERROR,
                title=f"صيانة مطلوبة — {v.vehicle_code}",
                message=f"المركبة {v.plate_number} {'متأخرة' if days < 0 else f'موعد صيانتها خلال {days} يوم'}",
                icon="🔧",
                payload={
                    "vehicle_id": v.id,
                    "vehicle_code": v.vehicle_code,
                    "plate": v.plate_number,
                    "days_until": days,
                    "maintenance_date": str(v.next_maintenance),
                },
                target_roles=["admin", "manager"],
            )
            await bus.publish(event)

    except Exception as e:
        logger.error(f"Fleet maintenance check error: {e}")
    finally:
        await db.close()
        await bus.disconnect()
