"""
Fleet Real-Time Tracking — تتبع الأسطول المباشر
=================================================
GPS Updates → WebSocket → Live Map
GeoFence → تنبيه فوري عند الخروج
Speed Alert → تجاوز السرعة
Driver Mobile API → السائق يُرسل موقعه كل 30 ثانية
Route History → مسار المركبة طوال اليوم
"""

import uuid
import json
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal
from typing import Optional, List, Dict, Any
from math import radians, cos, sin, asin, sqrt

from sqlalchemy import String, Numeric, DateTime, Integer, Boolean, ForeignKey, Date, Text, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks

from app.db.session import Base, get_db
from app.core.permissions import require_permission, get_current_user_payload
from app.events.event_bus import Events, Event, EventType, EventSeverity, publish_event
from app.websocket.manager import ws_manager

logger = __import__('logging').getLogger(__name__)


def gen_uuid(): return str(uuid.uuid4())


# ══════════════════════════════════════════════════════════
#  DATABASE MODELS
# ══════════════════════════════════════════════════════════

class VehicleGPSLog(Base):
    """سجل مسارات المركبات — كل نقطة GPS"""
    __tablename__ = "vehicle_gps_logs"
    __table_args__ = (
        Index("ix_gps_vehicle_time", "vehicle_id", "recorded_at"),
        Index("ix_gps_tenant_date", "tenant_id", "log_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    vehicle_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    lat: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    lng: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    speed_kmh: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))
    heading: Mapped[Optional[int]] = mapped_column(Integer)    # 0-360 درجة
    altitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2))
    accuracy: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))  # دقة GPS بالمتر

    area: Mapped[Optional[str]] = mapped_column(String(200))
    odometer_km: Mapped[Optional[int]] = mapped_column(Integer)

    engine_on: Mapped[bool] = mapped_column(Boolean, default=True)
    fuel_level: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))

    log_date: Mapped[date] = mapped_column(Date, index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GeoFence(Base):
    """مناطق جغرافية محددة — تنبيه عند الدخول أو الخروج"""
    __tablename__ = "geo_fences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200))
    fence_type: Mapped[str] = mapped_column(String(20), default="circle")
    # circle | polygon

    # للـ circle
    center_lat: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    center_lng: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    radius_meters: Mapped[Optional[int]] = mapped_column(Integer)

    # للـ polygon — قائمة نقاط JSON
    polygon_points: Mapped[Optional[str]] = mapped_column(Text)

    alert_on_exit:  Mapped[bool] = mapped_column(Boolean, default=True)
    alert_on_enter: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DeliveryOrder(Base):
    """أمر توصيلة مرتبط بمركبة"""
    __tablename__ = "delivery_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    vehicle_id: Mapped[str] = mapped_column(String(36), nullable=False)
    invoice_id: Mapped[Optional[str]] = mapped_column(String(36))
    invoice_number: Mapped[Optional[str]] = mapped_column(String(50))

    customer_name: Mapped[str] = mapped_column(String(200))
    delivery_address: Mapped[str] = mapped_column(Text)
    dest_lat: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    dest_lng: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))

    sequence: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    # pending | en_route | arrived | delivered | failed

    estimated_arrival: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    actual_arrival: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    notes: Mapped[Optional[str]] = mapped_column(Text)
    signature_url: Mapped[Optional[str]] = mapped_column(String(500))
    proof_photo_url: Mapped[Optional[str]] = mapped_column(String(500))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ══════════════════════════════════════════════════════════
#  GPS UTILS
# ══════════════════════════════════════════════════════════

def haversine_distance(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """المسافة بين نقطتين بالمتر (Haversine formula)"""
    R = 6371000  # نصف قطر الأرض بالمتر
    lat1, lng1, lat2, lng2 = map(radians, [lat1, lng1, lat2, lng2])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlng/2)**2
    return 2 * R * asin(sqrt(a))


def is_inside_circle(lat: float, lng: float,
                     center_lat: float, center_lng: float, radius_m: float) -> bool:
    """هل النقطة داخل الدائرة؟"""
    return haversine_distance(lat, lng, center_lat, center_lng) <= radius_m


# ══════════════════════════════════════════════════════════
#  FLEET TRACKING SERVICE
# ══════════════════════════════════════════════════════════

class FleetTrackingService:
    SPEED_LIMIT_KMH = 120   # حد السرعة الافتراضي

    async def process_gps_update(
        self,
        db: AsyncSession,
        tenant_id: str,
        vehicle_id: str,
        lat: float,
        lng: float,
        speed: float,
        area: Optional[str] = None,
        fuel: Optional[float] = None,
        engine_on: bool = True,
        heading: Optional[int] = None,
    ):
        """معالجة تحديث GPS جديد"""
        from app.models.all_models import Vehicle

        now = datetime.now(timezone.utc)

        # 1. جلب المركبة
        vehicle = await db.scalar(
            select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.tenant_id == tenant_id)
        )
        if not vehicle:
            raise ValueError("المركبة غير موجودة")

        # 2. تحديث موقع المركبة الحالي
        vehicle.gps_lat = Decimal(str(lat))
        vehicle.gps_lng = Decimal(str(lng))
        if area: vehicle.current_area = area

        # 3. حفظ سجل GPS
        log = VehicleGPSLog(
            tenant_id=tenant_id,
            vehicle_id=vehicle_id,
            lat=Decimal(str(lat)),
            lng=Decimal(str(lng)),
            speed_kmh=Decimal(str(speed)),
            heading=heading,
            fuel_level=Decimal(str(fuel)) if fuel is not None else None,
            area=area,
            engine_on=engine_on,
            log_date=now.date(),
            recorded_at=now,
        )
        db.add(log)

        # 4. إرسال GPS update عبر WebSocket
        from app.models.all_models import Employee
        driver = await db.get(Employee, vehicle.driver_id) if vehicle.driver_id else None
        driver_name = driver.full_name if driver else "غير معين"

        gps_event = Events.vehicle_gps(
            tenant_id=tenant_id,
            vehicle_id=vehicle_id,
            vehicle_code=vehicle.vehicle_code,
            lat=lat, lng=lng, speed=speed,
            area=area or "", driver=driver_name,
        )
        await publish_event(gps_event)

        # 5. فحص السرعة
        if speed > self.SPEED_LIMIT_KMH:
            speed_event = Events.speed_alert(
                tenant_id=tenant_id,
                vehicle_code=vehicle.vehicle_code,
                speed=speed,
                limit=self.SPEED_LIMIT_KMH,
                driver=driver_name,
                lat=lat, lng=lng,
            )
            await publish_event(speed_event)

        # 6. فحص GeoFences
        fences = await db.scalars(
            select(GeoFence).where(
                GeoFence.tenant_id == tenant_id,
                GeoFence.is_active == True,
                GeoFence.fence_type == "circle",
                GeoFence.alert_on_exit == True,
            )
        )
        for fence in fences.all():
            inside = is_inside_circle(
                lat, lng,
                float(fence.center_lat), float(fence.center_lng),
                float(fence.radius_meters or 1000),
            )
            if not inside and fence.alert_on_exit:
                exit_event = Event(
                    event_type=EventType.VEHICLE_GEOFENCE_EXIT,
                    tenant_id=tenant_id,
                    module="fleet",
                    severity=EventSeverity.WARNING,
                    title=f"خروج من المنطقة — {vehicle.vehicle_code}",
                    message=f"المركبة {vehicle.vehicle_code} خرجت من منطقة '{fence.name}'",
                    icon="🚨",
                    payload={
                        "vehicle_code": vehicle.vehicle_code,
                        "fence_name": fence.name,
                        "lat": lat, "lng": lng,
                    },
                    target_roles=["admin", "manager"],
                )
                await publish_event(exit_event)

        await db.flush()
        return {"status": "ok", "vehicle": vehicle.vehicle_code, "lat": lat, "lng": lng}

    async def get_live_positions(self, db: AsyncSession, tenant_id: str) -> List[Dict]:
        """مواقع كل المركبات الآن"""
        from app.models.all_models import Vehicle, Employee

        vehicles = await db.scalars(
            select(Vehicle).where(Vehicle.tenant_id == tenant_id)
        )
        result = []
        for v in vehicles.all():
            driver = await db.get(Employee, v.driver_id) if v.driver_id else None
            if v.gps_lat:
                result.append({
                    "vehicle_id": v.id,
                    "vehicle_code": v.vehicle_code,
                    "plate": v.plate_number,
                    "lat": float(v.gps_lat),
                    "lng": float(v.gps_lng),
                    "status": v.status,
                    "area": v.current_area,
                    "driver": driver.full_name if driver else None,
                    "driver_id": v.driver_id,
                })
        return result

    async def get_route_history(
        self, db: AsyncSession, tenant_id: str, vehicle_id: str,
        for_date: date
    ) -> List[Dict]:
        """مسار مركبة في يوم معين"""
        logs = await db.scalars(
            select(VehicleGPSLog).where(
                VehicleGPSLog.tenant_id == tenant_id,
                VehicleGPSLog.vehicle_id == vehicle_id,
                VehicleGPSLog.log_date == for_date,
            ).order_by(VehicleGPSLog.recorded_at)
        )
        points = []
        total_km = Decimal("0")
        prev = None

        for log in logs.all():
            if prev:
                dist = haversine_distance(
                    float(prev.lat), float(prev.lng),
                    float(log.lat), float(log.lng)
                )
                total_km += Decimal(str(dist / 1000))
            prev = log
            points.append({
                "lat": float(log.lat), "lng": float(log.lng),
                "speed": float(log.speed_kmh or 0),
                "time": log.recorded_at.isoformat(),
                "area": log.area,
            })

        return {
            "vehicle_id": vehicle_id,
            "date": str(for_date),
            "points": points,
            "total_km": float(total_km.quantize(Decimal("0.1"))),
            "points_count": len(points),
        }


fleet_service = FleetTrackingService()


# ══════════════════════════════════════════════════════════
#  API
# ══════════════════════════════════════════════════════════

router = APIRouter(prefix="/fleet-tracking", tags=["Fleet Real-Time Tracking"])


class GPSUpdateIn(BaseModel):
    vehicle_id: str
    lat: float
    lng: float
    speed_kmh: float = 0
    heading: Optional[int] = None
    fuel_level: Optional[float] = None
    engine_on: bool = True
    area: Optional[str] = None


class DeliveryUpdateIn(BaseModel):
    status: str   # arrived | delivered | failed
    notes: Optional[str] = None


@router.post("/gps")
async def update_gps(
    body: GPSUpdateIn,
    background_tasks: BackgroundTasks,
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """
    السائق يُرسل موقعه — يُستدعى من تطبيق الموبايل كل 30 ثانية
    يقبل: fleet_driver | admin | manager
    """
    result = await fleet_service.process_gps_update(
        db=db,
        tenant_id=payload["tenant"],
        vehicle_id=body.vehicle_id,
        lat=body.lat, lng=body.lng,
        speed=body.speed_kmh,
        area=body.area,
        fuel=body.fuel_level,
        engine_on=body.engine_on,
        heading=body.heading,
    )
    await db.commit()
    return result


@router.post("/gps/bulk")
async def update_gps_bulk(
    updates: List[GPSUpdateIn],
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """تحديث مواقع متعددة دفعة واحدة — للأجهزة المخزّنة offline"""
    results = []
    for upd in updates:
        try:
            r = await fleet_service.process_gps_update(
                db=db, tenant_id=payload["tenant"],
                vehicle_id=upd.vehicle_id,
                lat=upd.lat, lng=upd.lng,
                speed=upd.speed_kmh, area=upd.area,
            )
            results.append({"vehicle_id": upd.vehicle_id, "status": "ok"})
        except Exception as e:
            results.append({"vehicle_id": upd.vehicle_id, "status": "error", "msg": str(e)})
    await db.commit()
    return {"updated": len([r for r in results if r["status"] == "ok"]), "results": results}


@router.get("/live-positions")
async def live_positions(
    user: dict = Depends(require_permission("fleet:read")),
    db: AsyncSession = Depends(get_db),
):
    """مواقع كل المركبات الحية"""
    positions = await fleet_service.get_live_positions(db, user["tenant_id"])

    # بث المواقع عبر WebSocket أيضاً
    await ws_manager.broadcast_fleet_positions(user["tenant_id"], positions)
    return {"count": len(positions), "vehicles": positions}


@router.get("/route-history/{vehicle_id}")
async def route_history(
    vehicle_id: str,
    for_date: date = Query(...),
    user: dict = Depends(require_permission("fleet:read")),
    db: AsyncSession = Depends(get_db),
):
    return await fleet_service.get_route_history(db, user["tenant_id"], vehicle_id, for_date)


@router.get("/delivery-orders")
async def list_delivery_orders(
    vehicle_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    user: dict = Depends(require_permission("fleet:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [DeliveryOrder.tenant_id == tid]
    if vehicle_id: filters.append(DeliveryOrder.vehicle_id == vehicle_id)
    if status:     filters.append(DeliveryOrder.status == status)

    result = await db.scalars(
        select(DeliveryOrder).where(and_(*filters))
        .order_by(DeliveryOrder.sequence)
    )
    orders = result.all()
    return [{
        "id": o.id, "vehicle_id": o.vehicle_id,
        "customer": o.customer_name, "address": o.delivery_address,
        "status": o.status, "sequence": o.sequence,
        "invoice_number": o.invoice_number,
        "dest": {"lat": float(o.dest_lat), "lng": float(o.dest_lng)} if o.dest_lat else None,
        "estimated_arrival": o.estimated_arrival.isoformat() if o.estimated_arrival else None,
    } for o in orders]


@router.post("/delivery-orders/{order_id}/update")
async def update_delivery(
    order_id: str,
    body: DeliveryUpdateIn,
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """السائق يُحدِّث حالة التوصيلة"""
    order = await db.scalar(
        select(DeliveryOrder).where(
            DeliveryOrder.id == order_id,
            DeliveryOrder.tenant_id == payload["tenant"],
        )
    )
    if not order: raise HTTPException(404, "الأمر غير موجود")

    now = datetime.now(timezone.utc)
    order.status = body.status
    order.notes = body.notes

    if body.status == "arrived":
        order.actual_arrival = now
    elif body.status == "delivered":
        order.completed_at = now
        from app.models.all_models import Vehicle
        vehicle = await db.get(Vehicle, order.vehicle_id)
        v_code = vehicle.vehicle_code if vehicle else ""
        driver_name = payload.get("username", "السائق")

        event = Events.delivery_done(
            tenant_id=payload["tenant"],
            vehicle_code=v_code,
            driver=driver_name,
            order_id=order_id,
            customer=order.customer_name,
            lat=0, lng=0,
        )
        await publish_event(event)

    await db.commit()
    return {"status": order.status, "order_id": order_id}


@router.post("/geo-fences", status_code=201)
async def create_geofence(
    name: str = Query(...),
    center_lat: float = Query(...),
    center_lng: float = Query(...),
    radius_meters: int = Query(1000),
    user: dict = Depends(require_permission("fleet:create")),
    db: AsyncSession = Depends(get_db),
):
    fence = GeoFence(
        tenant_id=user["tenant_id"],
        name=name,
        fence_type="circle",
        center_lat=Decimal(str(center_lat)),
        center_lng=Decimal(str(center_lng)),
        radius_meters=radius_meters,
    )
    db.add(fence)
    await db.commit()
    await db.refresh(fence)
    return {"id": fence.id, "name": fence.name, "radius_meters": radius_meters}


@router.get("/stats/today")
async def fleet_stats_today(
    user: dict = Depends(require_permission("fleet:read")),
    db: AsyncSession = Depends(get_db),
):
    """إحصائيات الأسطول اليومية"""
    from sqlalchemy import func as sqlfunc
    from app.models.all_models import Vehicle

    tid = user["tenant_id"]
    today = datetime.now(timezone.utc).date()

    vehicles = await db.scalars(select(Vehicle).where(Vehicle.tenant_id == tid))
    vlist = vehicles.all()

    total_deliveries = await db.scalar(
        select(sqlfunc.count()).where(
            DeliveryOrder.tenant_id == tid,
            DeliveryOrder.status == "delivered",
            sqlfunc.date(DeliveryOrder.completed_at) == today,
        )
    ) or 0

    active = sum(1 for v in vlist if v.status == "active")
    maintenance = sum(1 for v in vlist if v.status == "maintenance")

    return {
        "date": str(today),
        "total_vehicles": len(vlist),
        "active": active,
        "maintenance": maintenance,
        "idle": len(vlist) - active - maintenance,
        "deliveries_today": total_deliveries,
    }
