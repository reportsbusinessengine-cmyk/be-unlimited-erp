"""
Notification Service — مركز الإشعارات المركزي
================================================
يستقبل كل Events من Event Bus ويوجهها:
1. WebSocket   → للمستخدمين المتصلين الآن
2. Database    → لحفظ الإشعارات للمستخدمين غير المتصلين
3. Email       → للإشعارات المهمة
4. Push        → للموبايل (FCM) — قريباً

الاستخدام:
  notification_service.notify(event)  → يتعامل مع كل شيء تلقائياً
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import String, Boolean, DateTime, Text, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
from sqlalchemy import select, and_, func as sqlfunc

from app.db.session import Base, AsyncSessionLocal
from app.events.event_bus import Event, EventType, EventSeverity, get_event_bus
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
#  DATABASE MODEL
# ══════════════════════════════════════════════════════════

class Notification(Base):
    """إشعار مخزَّن في قاعدة البيانات"""
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True,
                                    default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), index=True)
    # None = broadcast لكل الـ tenant

    event_type: Mapped[str] = mapped_column(String(100))
    module: Mapped[str] = mapped_column(String(50), default="")
    severity: Mapped[str] = mapped_column(String(20), default="info")

    title: Mapped[str] = mapped_column(String(300))
    message: Mapped[str] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(String(10), default="🔔")
    action_url: Mapped[Optional[str]] = mapped_column(String(500))

    payload: Mapped[Optional[str]] = mapped_column(Text)  # JSON string

    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    # للإشعارات المؤقتة (تُحذف بعد x أيام)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# ══════════════════════════════════════════════════════════
#  NOTIFICATION SERVICE
# ══════════════════════════════════════════════════════════

class NotificationService:
    """
    الخدمة المركزية للإشعارات
    تعمل كـ background service تستمع لـ Redis وتوزع الإشعارات
    """

    # الأحداث التي تستحق حفظها في DB
    PERSIST_TYPES = {
        EventType.INVOICE_POSTED, EventType.INVOICE_OVERDUE,
        EventType.PAYMENT_RECEIVED, EventType.PAYMENT_MADE,
        EventType.STOCK_CRITICAL, EventType.STOCK_WARNING,
        EventType.APPROVAL_REQUESTED, EventType.APPROVAL_APPROVED,
        EventType.APPROVAL_REJECTED, EventType.APPROVAL_ESCALATED,
        EventType.PAYROLL_APPROVED, EventType.PAYROLL_POSTED,
        EventType.VAT_RETURN_DUE, EventType.LOGIN_FAILED,
        EventType.ACCOUNT_LOCKED, EventType.SUSPICIOUS_ACTIVITY,
        EventType.DELIVERY_COMPLETED, EventType.VEHICLE_SPEED_ALERT,
        EventType.VEHICLE_GEOFENCE_EXIT, EventType.DRIVER_OFFLINE,
        EventType.MAINTENANCE_DUE, EventType.SUBSCRIPTION_EXPIRING,
        EventType.LEAVE_REQUESTED, EventType.LEAVE_APPROVED,
    }

    # الأحداث التي تستحق إرسال email
    EMAIL_TYPES = {
        EventType.INVOICE_OVERDUE,
        EventType.APPROVAL_REQUESTED,
        EventType.ACCOUNT_LOCKED,
        EventType.SUSPICIOUS_ACTIVITY,
        EventType.SUBSCRIPTION_EXPIRING,
        EventType.VAT_RETURN_DUE,
        EventType.PAYROLL_APPROVED,
    }

    def __init__(self):
        self._running = False

    async def notify(self, event: Event):
        """النقطة الموحدة — تعالج أي event تلقائياً"""
        tasks = []

        # 1. WebSocket (دايماً)
        tasks.append(self._send_websocket(event))

        # 2. حفظ في DB (للأحداث المهمة)
        if event.event_type in self.PERSIST_TYPES:
            tasks.append(self._persist(event))

        # 3. Email (للأحداث الحرجة)
        if event.event_type in self.EMAIL_TYPES:
            tasks.append(self._send_email(event))

        await asyncio.gather(*tasks, return_exceptions=True)

    async def _send_websocket(self, event: Event):
        """إرسال عبر WebSocket"""
        try:
            await ws_manager.route_event(event)
        except Exception as e:
            logger.error(f"WS notify error: {e}")

    async def _persist(self, event: Event):
        """حفظ الإشعار في DB"""
        try:
            async with AsyncSessionLocal() as db:
                # لو targeted لـ users معينين → إشعار لكل واحد
                if event.target_user_ids:
                    for uid in event.target_user_ids:
                        notif = Notification(
                            tenant_id=event.tenant_id,
                            user_id=uid,
                            event_type=event.event_type,
                            module=event.module,
                            severity=event.severity,
                            title=event.title,
                            message=event.message,
                            icon=event.icon,
                            action_url=event.action_url,
                            payload=json.dumps(event.payload, ensure_ascii=False),
                        )
                        db.add(notif)
                else:
                    # إشعار عام للـ tenant
                    notif = Notification(
                        tenant_id=event.tenant_id,
                        user_id=None,
                        event_type=event.event_type,
                        module=event.module,
                        severity=event.severity,
                        title=event.title,
                        message=event.message,
                        icon=event.icon,
                        action_url=event.action_url,
                        payload=json.dumps(event.payload, ensure_ascii=False),
                    )
                    db.add(notif)

                await db.commit()
        except Exception as e:
            logger.error(f"Persist notification error: {e}")

    async def _send_email(self, event: Event):
        """إرسال email للإشعارات المهمة"""
        try:
            # يتطلب SMTP config في .env
            logger.info(f"Email notification queued: {event.event_type} | {event.title}")
            # TODO: استخدم fastapi-mail هنا
            # from fastapi_mail import FastMail, MessageSchema
            # ...
        except Exception as e:
            logger.error(f"Email notification error: {e}")

    # ── Background Listener ──────────────────────────────
    async def start_listener(self):
        """
        يشتغل في background يستمع لـ Redis ويعالج كل event
        يُشغَّل عند startup الـ API
        """
        self._running = True
        logger.info("NotificationService: Starting Redis listener...")

        bus = get_event_bus()

        # Subscribe لكل الـ channels بـ pattern
        redis = bus._redis
        if not redis:
            logger.error("NotificationService: Redis not connected!")
            return

        pubsub = redis.pubsub()
        pattern = "be_unlimited:*:events"
        await pubsub.psubscribe(pattern)
        logger.info(f"NotificationService: Subscribed to pattern: {pattern}")

        async for message in pubsub.listen():
            if not self._running:
                break
            if message["type"] == "pmessage":
                try:
                    event = Event.from_json(message["data"])
                    await self.notify(event)
                except Exception as e:
                    logger.error(f"Event processing error: {e}")

    def stop(self):
        self._running = False


# ══════════════════════════════════════════════════════════
#  HTTP API — قراءة وإدارة الإشعارات
# ══════════════════════════════════════════════════════════

from fastapi import APIRouter, Depends, Query
from app.db.session import get_db
from app.core.permissions import require_permission
from app.core.security import get_current_user_payload

notif_router = APIRouter(prefix="/notifications", tags=["Notifications"])


@notif_router.get("")
async def get_notifications(
    unread_only: bool = Query(False),
    module: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """جلب إشعارات المستخدم الحالي"""
    tid = payload["tenant"]
    uid = payload["sub"]

    filters = [
        Notification.tenant_id == tid,
        (Notification.user_id == uid) | (Notification.user_id.is_(None)),
    ]
    if unread_only:
        filters.append(Notification.is_read == False)
    if module:
        filters.append(Notification.module == module)

    total = await db.scalar(
        select(sqlfunc.count()).where(and_(*filters))
    )
    result = await db.scalars(
        select(Notification).where(and_(*filters))
        .order_by(Notification.created_at.desc())
        .offset(offset).limit(limit)
    )
    notifs = result.all()

    unread_count = await db.scalar(
        select(sqlfunc.count()).where(
            and_(
                Notification.tenant_id == tid,
                (Notification.user_id == uid) | (Notification.user_id.is_(None)),
                Notification.is_read == False,
            )
        )
    )

    return {
        "total": total,
        "unread_count": unread_count,
        "notifications": [
            {
                "id": n.id,
                "event_type": n.event_type,
                "module": n.module,
                "severity": n.severity,
                "title": n.title,
                "message": n.message,
                "icon": n.icon,
                "action_url": n.action_url,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in notifs
        ],
    }


@notif_router.post("/{notif_id}/read")
async def mark_read(
    notif_id: str,
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    notif = await db.get(Notification, notif_id)
    if notif and notif.tenant_id == payload["tenant"]:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        await db.commit()
    return {"status": "ok"}


@notif_router.post("/read-all")
async def mark_all_read(
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    tid = payload["tenant"]
    uid = payload["sub"]
    result = await db.scalars(
        select(Notification).where(
            Notification.tenant_id == tid,
            (Notification.user_id == uid) | (Notification.user_id.is_(None)),
            Notification.is_read == False,
        )
    )
    count = 0
    for n in result.all():
        n.is_read = True
        n.read_at = datetime.now(timezone.utc)
        count += 1
    await db.commit()
    return {"marked_read": count}


@notif_router.delete("/clear")
async def clear_old_notifications(
    days: int = Query(30, ge=1, le=365),
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """حذف الإشعارات القديمة المقروءة"""
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.scalars(
        select(Notification).where(
            Notification.tenant_id == payload["tenant"],
            Notification.is_read == True,
            Notification.created_at < cutoff,
        )
    )
    deleted = 0
    for n in result.all():
        await db.delete(n)
        deleted += 1
    await db.commit()
    return {"deleted": deleted}


# Singleton
notification_service = NotificationService()
