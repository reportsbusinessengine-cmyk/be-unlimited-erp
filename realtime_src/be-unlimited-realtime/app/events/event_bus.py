"""
Event Bus — الناقل المركزي للأحداث
=====================================
كل Module يُرسل Events هنا.
كل WebSocket Client يستقبل منه.
Redis Pub/Sub هو الوسيط.

تدفق الحدث:
  Module → EventBus.publish() → Redis Channel → WebSocket Manager → Client Browser

مثال:
  فاتورة تُرحَّل → accounting.invoice_posted → Browser يستقبل toast + يحدث KPI
  مخزون ينفد   → warehouse.stock_critical  → Browser يعرض alert أحمر
  سائق يتحرك   → fleet.gps_update         → Browser يحرك الـ pin على الخريطة
"""

import json
import uuid
import asyncio
from datetime import datetime, timezone
from typing import Optional, Any, Dict, Callable, List
from enum import Enum
from dataclasses import dataclass, asdict, field
import logging

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
#  EVENT TYPES — كل أنواع الأحداث في النظام
# ══════════════════════════════════════════════════════════

class EventType(str, Enum):
    # ── Accounting ────────────────────────────────────────
    INVOICE_POSTED          = "accounting.invoice_posted"
    INVOICE_OVERDUE         = "accounting.invoice_overdue"
    PAYMENT_RECEIVED        = "accounting.payment_received"
    PAYMENT_MADE            = "accounting.payment_made"
    PAYROLL_POSTED          = "accounting.payroll_posted"
    PERIOD_CLOSED           = "accounting.period_closed"
    CASH_POSITION_UPDATED   = "accounting.cash_position"
    VAT_RETURN_DUE          = "accounting.vat_return_due"

    # ── Warehouse ─────────────────────────────────────────
    STOCK_CRITICAL          = "warehouse.stock_critical"
    STOCK_WARNING           = "warehouse.stock_warning"
    STOCK_ADJUSTED          = "warehouse.stock_adjusted"
    STOCK_TRANSFERRED       = "warehouse.stock_transferred"
    GOODS_RECEIVED          = "warehouse.goods_received"
    STOCK_COUNT_UPDATED     = "warehouse.count_updated"

    # ── Sales ─────────────────────────────────────────────
    SALE_CREATED            = "sales.sale_created"
    SALE_TARGET_ACHIEVED    = "sales.target_achieved"
    NEW_CUSTOMER            = "sales.new_customer"
    QUOTE_SENT              = "sales.quote_sent"

    # ── Fleet ─────────────────────────────────────────────
    VEHICLE_GPS_UPDATE      = "fleet.gps_update"
    VEHICLE_STARTED         = "fleet.vehicle_started"
    VEHICLE_STOPPED         = "fleet.vehicle_stopped"
    VEHICLE_SPEED_ALERT     = "fleet.speed_alert"
    VEHICLE_GEOFENCE_EXIT   = "fleet.geofence_exit"
    VEHICLE_GEOFENCE_ENTER  = "fleet.geofence_enter"
    DELIVERY_COMPLETED      = "fleet.delivery_completed"
    DRIVER_OFFLINE          = "fleet.driver_offline"
    FUEL_LOW                = "fleet.fuel_low"
    MAINTENANCE_DUE         = "fleet.maintenance_due"

    # ── HR ────────────────────────────────────────────────
    LEAVE_REQUESTED         = "hr.leave_requested"
    LEAVE_APPROVED          = "hr.leave_approved"
    EMPLOYEE_CLOCKIN        = "hr.employee_clockin"
    EMPLOYEE_CLOCKOUT       = "hr.employee_clockout"
    PAYROLL_APPROVED        = "hr.payroll_approved"

    # ── Approvals ─────────────────────────────────────────
    APPROVAL_REQUESTED      = "approval.requested"
    APPROVAL_APPROVED       = "approval.approved"
    APPROVAL_REJECTED       = "approval.rejected"
    APPROVAL_ESCALATED      = "approval.escalated"

    # ── Security ──────────────────────────────────────────
    LOGIN_SUCCESS           = "security.login"
    LOGIN_FAILED            = "security.login_failed"
    ACCOUNT_LOCKED          = "security.account_locked"
    SUSPICIOUS_ACTIVITY     = "security.suspicious"

    # ── System ────────────────────────────────────────────
    SYSTEM_ALERT            = "system.alert"
    BACKUP_COMPLETED        = "system.backup"
    SUBSCRIPTION_EXPIRING   = "system.subscription_expiring"
    MODULE_ENABLED          = "system.module_enabled"

    # ── Dashboard KPIs ────────────────────────────────────
    KPI_UPDATED             = "dashboard.kpi_updated"
    CHART_DATA_UPDATED      = "dashboard.chart_updated"


class EventSeverity(str, Enum):
    INFO     = "info"
    SUCCESS  = "success"
    WARNING  = "warning"
    ERROR    = "error"
    CRITICAL = "critical"


# ══════════════════════════════════════════════════════════
#  EVENT SCHEMA
# ══════════════════════════════════════════════════════════

@dataclass
class Event:
    """الحدث الموحد — كل Event في النظام يتبع هذا الشكل"""
    event_type: str
    tenant_id: str
    payload: Dict[str, Any]

    # Optional fields
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    module: str = ""
    severity: str = EventSeverity.INFO
    user_id: Optional[str] = None
    branch_id: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # Notification display
    title: str = ""
    message: str = ""
    icon: str = "🔔"
    action_url: Optional[str] = None

    # Targeting
    target_roles: List[str] = field(default_factory=list)   # [] = all roles
    target_user_ids: List[str] = field(default_factory=list)  # [] = broadcast

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, default=str)

    @classmethod
    def from_json(cls, data: str) -> "Event":
        d = json.loads(data)
        return cls(**d)

    @classmethod
    def from_dict(cls, d: dict) -> "Event":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


# ══════════════════════════════════════════════════════════
#  EVENT FACTORY — بناء Events جاهزة للاستخدام
# ══════════════════════════════════════════════════════════

class Events:
    """Factory لإنشاء Events بسهولة من أي Module"""

    @staticmethod
    def invoice_posted(tenant_id, invoice_number, total, customer_name, user_id=None):
        return Event(
            event_type=EventType.INVOICE_POSTED,
            tenant_id=tenant_id,
            module="accounting",
            severity=EventSeverity.SUCCESS,
            user_id=user_id,
            title="فاتورة جديدة",
            message=f"تم ترحيل الفاتورة {invoice_number} — {total:,.2f} جنيه",
            icon="🧾",
            payload={
                "invoice_number": invoice_number,
                "total": float(total),
                "customer": customer_name,
            },
            target_roles=["admin", "accountant", "manager"],
        )

    @staticmethod
    def stock_critical(tenant_id, product_name, sku, qty, reorder_level, warehouse):
        return Event(
            event_type=EventType.STOCK_CRITICAL,
            tenant_id=tenant_id,
            module="warehouse",
            severity=EventSeverity.CRITICAL,
            title="مخزون حرج!",
            message=f"الصنف '{product_name}' ({sku}) وصل {qty} وحدة فقط",
            icon="🔴",
            payload={
                "product_name": product_name,
                "sku": sku,
                "current_qty": qty,
                "reorder_level": reorder_level,
                "warehouse": warehouse,
            },
            target_roles=["admin", "warehouse_mgr", "manager"],
        )

    @staticmethod
    def vehicle_gps(tenant_id, vehicle_id, vehicle_code, lat, lng, speed, area, driver):
        return Event(
            event_type=EventType.VEHICLE_GPS_UPDATE,
            tenant_id=tenant_id,
            module="fleet",
            severity=EventSeverity.INFO,
            title=f"تحديث موقع {vehicle_code}",
            message=f"{driver} — {area} — {speed} كم/س",
            icon="🚚",
            payload={
                "vehicle_id": vehicle_id,
                "vehicle_code": vehicle_code,
                "lat": lat,
                "lng": lng,
                "speed_kmh": speed,
                "area": area,
                "driver": driver,
            },
        )

    @staticmethod
    def speed_alert(tenant_id, vehicle_code, speed, limit, driver, lat, lng):
        return Event(
            event_type=EventType.VEHICLE_SPEED_ALERT,
            tenant_id=tenant_id,
            module="fleet",
            severity=EventSeverity.WARNING,
            title=f"تحذير سرعة — {vehicle_code}",
            message=f"السائق {driver} يسير بسرعة {speed} كم/س (الحد {limit})",
            icon="⚠️",
            payload={
                "vehicle_code": vehicle_code,
                "speed": speed,
                "limit": limit,
                "driver": driver,
                "lat": lat, "lng": lng,
            },
            target_roles=["admin", "manager"],
        )

    @staticmethod
    def delivery_done(tenant_id, vehicle_code, driver, order_id, customer, lat, lng):
        return Event(
            event_type=EventType.DELIVERY_COMPLETED,
            tenant_id=tenant_id,
            module="fleet",
            severity=EventSeverity.SUCCESS,
            title="توصيلة مكتملة",
            message=f"{driver} أكمل توصيلة للعميل {customer}",
            icon="✅",
            payload={
                "vehicle_code": vehicle_code,
                "driver": driver,
                "order_id": order_id,
                "customer": customer,
                "lat": lat, "lng": lng,
            },
        )

    @staticmethod
    def approval_requested(tenant_id, doc_type, doc_number, amount, requested_by, approver_id):
        return Event(
            event_type=EventType.APPROVAL_REQUESTED,
            tenant_id=tenant_id,
            module="approvals",
            severity=EventSeverity.WARNING,
            title=f"طلب موافقة — {doc_type}",
            message=f"{doc_number} بقيمة {amount:,.0f} جنيه — من {requested_by}",
            icon="📋",
            payload={
                "doc_type": doc_type,
                "doc_number": doc_number,
                "amount": float(amount),
                "requested_by": requested_by,
            },
            target_user_ids=[approver_id],
        )

    @staticmethod
    def login_failed(tenant_id, username, ip_address, attempts):
        return Event(
            event_type=EventType.LOGIN_FAILED,
            tenant_id=tenant_id,
            module="security",
            severity=EventSeverity.ERROR if attempts >= 3 else EventSeverity.WARNING,
            title="محاولة دخول فاشلة",
            message=f"المستخدم {username} من IP {ip_address} — محاولة {attempts}",
            icon="🔒",
            payload={"username": username, "ip": ip_address, "attempts": attempts},
            target_roles=["admin", "super_admin"],
        )

    @staticmethod
    def kpi_update(tenant_id, kpi_name, value, unit, change_pct, trend):
        return Event(
            event_type=EventType.KPI_UPDATED,
            tenant_id=tenant_id,
            module="dashboard",
            severity=EventSeverity.INFO,
            title="تحديث KPI",
            message=f"{kpi_name}: {value} {unit}",
            icon="📊",
            payload={
                "kpi_name": kpi_name,
                "value": value,
                "unit": unit,
                "change_pct": change_pct,
                "trend": trend,
            },
        )

    @staticmethod
    def payroll_approved(tenant_id, period, total_net, employee_count, approved_by):
        return Event(
            event_type=EventType.PAYROLL_APPROVED,
            tenant_id=tenant_id,
            module="hr",
            severity=EventSeverity.SUCCESS,
            title="رواتب معتمدة",
            message=f"رواتب {period} — {total_net:,.0f} جنيه — {employee_count} موظف",
            icon="💵",
            payload={
                "period": period,
                "total_net": float(total_net),
                "employee_count": employee_count,
                "approved_by": approved_by,
            },
            target_roles=["admin", "hr_officer", "accountant"],
        )

    @staticmethod
    def vat_return_due(tenant_id, period, amount_due, deadline):
        return Event(
            event_type=EventType.VAT_RETURN_DUE,
            tenant_id=tenant_id,
            module="accounting",
            severity=EventSeverity.WARNING,
            title="موعد إقرار ض.ق.م",
            message=f"الإقرار عن {period} — مستحق: {amount_due:,.2f} جنيه — الموعد: {deadline}",
            icon="🧾",
            payload={"period": period, "amount_due": float(amount_due), "deadline": deadline},
            target_roles=["admin", "accountant"],
        )


# ══════════════════════════════════════════════════════════
#  EVENT BUS — Redis Pub/Sub
# ══════════════════════════════════════════════════════════

class EventBus:
    """
    الناقل المركزي — يستخدم Redis Pub/Sub
    Channel naming: be_unlimited:{tenant_id}:events
    """

    CHANNEL_PREFIX = "be_unlimited"

    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self._redis: Optional[aioredis.Redis] = None
        self._subscribers: Dict[str, List[Callable]] = {}

    async def connect(self):
        self._redis = aioredis.from_url(self.redis_url, decode_responses=True)
        logger.info("EventBus: Redis connected")

    async def disconnect(self):
        if self._redis:
            await self._redis.close()

    def _channel(self, tenant_id: str) -> str:
        return f"{self.CHANNEL_PREFIX}:{tenant_id}:events"

    def _global_channel(self) -> str:
        return f"{self.CHANNEL_PREFIX}:global:events"

    async def publish(self, event: Event) -> bool:
        """نشر حدث على Redis Channel"""
        if not self._redis:
            logger.warning("EventBus not connected, event dropped")
            return False

        try:
            channel = self._channel(event.tenant_id)
            await self._redis.publish(channel, event.to_json())

            # للأحداث الخطيرة، انشرها أيضاً على Global
            if event.severity in (EventSeverity.CRITICAL, EventSeverity.ERROR):
                await self._redis.publish(self._global_channel(), event.to_json())

            # حفظ آخر 100 event لكل tenant
            history_key = f"{self.CHANNEL_PREFIX}:{event.tenant_id}:history"
            await self._redis.lpush(history_key, event.to_json())
            await self._redis.ltrim(history_key, 0, 99)
            await self._redis.expire(history_key, 86400 * 7)  # 7 أيام

            logger.debug(f"Event published: {event.event_type} → {channel}")
            return True

        except Exception as e:
            logger.error(f"EventBus publish error: {e}")
            return False

    async def get_history(self, tenant_id: str, limit: int = 50) -> List[Event]:
        """جلب آخر الأحداث من الـ history"""
        if not self._redis:
            return []
        history_key = f"{self.CHANNEL_PREFIX}:{tenant_id}:history"
        raw = await self._redis.lrange(history_key, 0, limit - 1)
        events = []
        for r in raw:
            try:
                events.append(Event.from_json(r))
            except Exception:
                pass
        return events

    async def subscribe(self, tenant_id: str, callback: Callable):
        """Subscribe لأحداث tenant معين"""
        if not self._redis:
            return

        pubsub = self._redis.pubsub()
        channel = self._channel(tenant_id)
        await pubsub.subscribe(channel)

        async for message in pubsub.listen():
            if message["type"] == "message":
                try:
                    event = Event.from_json(message["data"])
                    await callback(event)
                except Exception as e:
                    logger.error(f"Event callback error: {e}")


# ══════════════════════════════════════════════════════════
#  SINGLETON
# ══════════════════════════════════════════════════════════
_event_bus: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    global _event_bus
    if _event_bus is None:
        from app.core.config import settings
        _event_bus = EventBus(settings.REDIS_URL)
    return _event_bus


async def publish_event(event: Event) -> bool:
    """Helper function — ينشر event من أي مكان في الكود"""
    bus = get_event_bus()
    return await bus.publish(event)
