"""
HR API — Employees, Payroll, Attendance
Fleet API — Vehicles, Deliveries, Tracking
Admin API — Tenants, Subscriptions, Modules (Super Admin only)
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from pydantic import BaseModel

from app.db.session import get_db
from app.models.all_models import Employee, Vehicle, Tenant, Subscription, AuditLog
from app.core.permissions import require_permission, require_super_admin

# ════════════════════════════════════════════════════════════
#  HR ROUTER
# ════════════════════════════════════════════════════════════
hr_router = APIRouter(prefix="/hr", tags=["Human Resources"])


class EmployeeIn(BaseModel):
    emp_code: str
    full_name: str
    national_id: Optional[str] = None
    department: Optional[str] = None
    position: Optional[str] = None
    hire_date: date
    base_salary: Decimal
    housing_allowance: Decimal = Decimal("0")
    transport_allowance: Decimal = Decimal("0")
    phone: Optional[str] = None
    email: Optional[str] = None
    branch_id: Optional[str] = None


@hr_router.get("/employees")
async def list_employees(
    department: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(require_permission("hr:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [Employee.tenant_id == tid]
    if department: filters.append(Employee.department == department)
    if status: filters.append(Employee.status == status)
    if search: filters.append(Employee.full_name.ilike(f"%{search}%"))

    total = await db.scalar(select(func.count()).where(and_(*filters)))
    result = await db.scalars(
        select(Employee).where(and_(*filters))
        .order_by(Employee.full_name)
        .offset((page - 1) * page_size).limit(page_size)
    )
    emps = result.all()
    return {
        "total": total, "page": page,
        "data": [{
            "id": e.id, "emp_code": e.emp_code, "full_name": e.full_name,
            "department": e.department, "position": e.position,
            "hire_date": str(e.hire_date), "base_salary": float(e.base_salary),
            "status": e.status, "phone": e.phone,
        } for e in emps]
    }


@hr_router.post("/employees", status_code=201)
async def create_employee(
    body: EmployeeIn,
    user: dict = Depends(require_permission("hr:create")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    exists = await db.scalar(
        select(Employee).where(Employee.tenant_id == tid, Employee.emp_code == body.emp_code)
    )
    if exists:
        raise HTTPException(409, f"كود الموظف {body.emp_code} مستخدم مسبقاً")

    emp = Employee(tenant_id=tid, **body.model_dump())
    db.add(emp)
    db.add(AuditLog(
        tenant_id=tid, user_id=user["user_id"],
        action="CREATE", module="hr", entity_type="Employee"
    ))
    await db.commit()
    await db.refresh(emp)
    return {"id": emp.id, "emp_code": emp.emp_code, "full_name": emp.full_name}


@hr_router.get("/employees/{emp_id}")
async def get_employee(
    emp_id: str,
    user: dict = Depends(require_permission("hr:read")),
    db: AsyncSession = Depends(get_db),
):
    emp = await db.scalar(select(Employee).where(Employee.id == emp_id, Employee.tenant_id == user["tenant_id"]))
    if not emp:
        raise HTTPException(404, "الموظف غير موجود")
    return {
        "id": emp.id, "emp_code": emp.emp_code, "full_name": emp.full_name,
        "national_id": emp.national_id, "department": emp.department,
        "position": emp.position, "hire_date": str(emp.hire_date),
        "base_salary": float(emp.base_salary),
        "housing_allowance": float(emp.housing_allowance),
        "transport_allowance": float(emp.transport_allowance),
        "total_package": float(emp.base_salary + emp.housing_allowance + emp.transport_allowance),
        "status": emp.status, "phone": emp.phone, "email": emp.email,
    }


@hr_router.post("/payroll/run")
async def run_payroll(
    month: int = Query(..., ge=1, le=12),
    year: int = Query(..., ge=2020),
    user: dict = Depends(require_permission("payroll:create")),
    db: AsyncSession = Depends(get_db),
):
    """Calculate monthly payroll for all active employees."""
    tid = user["tenant_id"]
    employees = await db.scalars(
        select(Employee).where(Employee.tenant_id == tid, Employee.status == "active")
    )
    emps = employees.all()

    payroll_summary = []
    total_gross = Decimal("0")
    total_net = Decimal("0")

    for e in emps:
        gross = e.base_salary + e.housing_allowance + e.transport_allowance
        # Egypt social insurance: 11% employee contribution
        social_ins = e.base_salary * Decimal("0.11")
        # Income tax simplified (real requires tax brackets)
        taxable = gross - social_ins
        income_tax = Decimal("0")
        if taxable > Decimal("15000"):
            income_tax = (taxable - Decimal("15000")) * Decimal("0.15")
        elif taxable > Decimal("7000"):
            income_tax = (taxable - Decimal("7000")) * Decimal("0.10")

        net = gross - social_ins - income_tax
        total_gross += gross
        total_net += net

        payroll_summary.append({
            "emp_code": e.emp_code,
            "full_name": e.full_name,
            "department": e.department,
            "base_salary": float(e.base_salary),
            "allowances": float(e.housing_allowance + e.transport_allowance),
            "gross_salary": float(gross),
            "social_insurance": float(social_ins),
            "income_tax": float(income_tax),
            "net_salary": float(net),
        })

    return {
        "period": f"{year}-{month:02d}",
        "employee_count": len(emps),
        "total_gross": float(total_gross),
        "total_net": float(total_net),
        "payroll": payroll_summary,
    }


@hr_router.get("/departments")
async def list_departments(
    user: dict = Depends(require_permission("hr:read")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.scalars(
        select(Employee.department, func.count().label("count"))
        .where(Employee.tenant_id == user["tenant_id"], Employee.status == "active")
        .group_by(Employee.department)
    )
    return [{"department": r[0] or "غير محدد", "count": r[1]} for r in result.all()]


# ════════════════════════════════════════════════════════════
#  FLEET ROUTER
# ════════════════════════════════════════════════════════════
fleet_router = APIRouter(prefix="/fleet", tags=["Fleet Management"])


class VehicleIn(BaseModel):
    vehicle_code: str
    plate_number: str
    vehicle_type: str
    driver_id: Optional[str] = None
    fuel_type: str = "diesel"

class GPSUpdate(BaseModel):
    vehicle_id: str
    lat: float
    lng: float
    speed_kmh: Optional[float] = None
    area: Optional[str] = None


@fleet_router.get("/vehicles")
async def list_vehicles(
    status: Optional[str] = Query(None),
    user: dict = Depends(require_permission("fleet:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [Vehicle.tenant_id == tid]
    if status: filters.append(Vehicle.status == status)

    result = await db.scalars(select(Vehicle).where(and_(*filters)))
    vehicles = result.all()

    summary = {"total": 0, "active": 0, "maintenance": 0, "idle": 0}
    data = []
    for v in vehicles:
        summary["total"] += 1
        summary[v.status] = summary.get(v.status, 0) + 1
        driver = await db.get(Employee, v.driver_id) if v.driver_id else None
        data.append({
            "id": v.id, "vehicle_code": v.vehicle_code,
            "plate_number": v.plate_number, "vehicle_type": v.vehicle_type,
            "status": v.status, "current_area": v.current_area,
            "gps": {"lat": float(v.gps_lat), "lng": float(v.gps_lng)} if v.gps_lat else None,
            "driver": driver.full_name if driver else None,
            "odometer_km": v.odometer_km,
            "last_maintenance": str(v.last_maintenance) if v.last_maintenance else None,
            "next_maintenance": str(v.next_maintenance) if v.next_maintenance else None,
        })

    return {"summary": summary, "vehicles": data}


@fleet_router.post("/vehicles", status_code=201)
async def create_vehicle(
    body: VehicleIn,
    user: dict = Depends(require_permission("fleet:create")),
    db: AsyncSession = Depends(get_db),
):
    v = Vehicle(tenant_id=user["tenant_id"], **body.model_dump())
    db.add(v)
    await db.commit()
    await db.refresh(v)
    return {"id": v.id, "vehicle_code": v.vehicle_code, "plate_number": v.plate_number}


@fleet_router.put("/vehicles/{vehicle_id}/status")
async def update_vehicle_status(
    vehicle_id: str,
    status: str = Query(...),
    user: dict = Depends(require_permission("fleet:update")),
    db: AsyncSession = Depends(get_db),
):
    allowed = {"active", "maintenance", "idle"}
    if status not in allowed:
        raise HTTPException(400, f"الحالة يجب أن تكون: {', '.join(allowed)}")
    v = await db.scalar(select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.tenant_id == user["tenant_id"]))
    if not v:
        raise HTTPException(404, "المركبة غير موجودة")
    old = v.status
    v.status = status
    db.add(AuditLog(
        tenant_id=user["tenant_id"], user_id=user["user_id"],
        action="UPDATE", module="fleet", entity_type="Vehicle", entity_id=v.id,
        changes={"status": {"before": old, "after": status}}
    ))
    await db.commit()
    return {"message": "تم تحديث حالة المركبة", "status": status}


@fleet_router.post("/vehicles/gps")
async def update_gps(
    body: GPSUpdate,
    user: dict = Depends(require_permission("fleet:update")),
    db: AsyncSession = Depends(get_db),
):
    """Update real-time GPS location. Called by mobile driver app or GPS device."""
    v = await db.scalar(select(Vehicle).where(Vehicle.id == body.vehicle_id, Vehicle.tenant_id == user["tenant_id"]))
    if not v:
        raise HTTPException(404, "المركبة غير موجودة")
    v.gps_lat = Decimal(str(body.lat))
    v.gps_lng = Decimal(str(body.lng))
    if body.area: v.current_area = body.area
    await db.commit()
    return {"message": "تم تحديث الموقع", "lat": body.lat, "lng": body.lng}


# ════════════════════════════════════════════════════════════
#  ADMIN ROUTER (Super Admin — BE Unlimited staff only)
# ════════════════════════════════════════════════════════════
admin_router = APIRouter(prefix="/admin", tags=["Admin Panel"])


class TenantCreateIn(BaseModel):
    name: str
    slug: str
    sector: str
    plan: str = "starter"
    max_users: int = 5

class ModulesUpdateIn(BaseModel):
    tenant_id: str
    modules: dict   # {"sales": True, "hr": False, ...}

class SubscriptionUpdateIn(BaseModel):
    tenant_id: str
    plan: str
    monthly_price: float
    ends_at: datetime


@admin_router.get("/tenants")
async def list_tenants(
    status: Optional[str] = Query(None),
    plan: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20),
    _: dict = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    filters = []
    if status == "active": filters.append(Tenant.is_active == True)
    if status == "inactive": filters.append(Tenant.is_active == False)
    if plan: filters.append(Tenant.plan == plan)
    if search: filters.append(Tenant.name.ilike(f"%{search}%"))

    total = await db.scalar(select(func.count(Tenant.id)).where(and_(*filters) if filters else True))
    result = await db.scalars(
        select(Tenant).where(and_(*filters) if filters else True)
        .order_by(Tenant.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    tenants = result.all()

    # Get user counts
    data = []
    for t in tenants:
        from app.models.all_models import User
        user_count = await db.scalar(select(func.count(User.id)).where(User.tenant_id == t.id))
        data.append({
            "id": t.id, "name": t.name, "slug": t.slug,
            "sector": t.sector, "plan": t.plan,
            "is_active": t.is_active, "max_users": t.max_users,
            "user_count": user_count,
            "modules_enabled": t.modules_enabled,
            "trial_ends_at": t.trial_ends_at,
            "subscription_ends_at": t.subscription_ends_at,
            "created_at": t.created_at,
        })

    return {"total": total, "page": page, "data": data}


@admin_router.post("/tenants", status_code=201)
async def create_tenant(
    body: TenantCreateIn,
    _: dict = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    exists = await db.scalar(select(Tenant).where(Tenant.slug == body.slug))
    if exists:
        raise HTTPException(409, "الـ slug مستخدم مسبقاً")
    t = Tenant(**body.model_dump())
    db.add(t)
    await db.commit()
    await db.refresh(t)
    return {"id": t.id, "slug": t.slug, "name": t.name}


@admin_router.put("/tenants/{tenant_id}/activate")
async def toggle_tenant(
    tenant_id: str,
    active: bool = Query(...),
    _: dict = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    t = await db.get(Tenant, tenant_id)
    if not t:
        raise HTTPException(404, "الشركة غير موجودة")
    t.is_active = active
    await db.commit()
    return {"message": f"تم {'تفعيل' if active else 'إيقاف'} الشركة", "is_active": active}


@admin_router.put("/tenants/modules")
async def update_modules(
    body: ModulesUpdateIn,
    _: dict = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    t = await db.get(Tenant, body.tenant_id)
    if not t:
        raise HTTPException(404, "الشركة غير موجودة")
    t.modules_enabled = body.modules
    await db.commit()
    return {"message": "تم تحديث الوحدات المفعّلة", "modules": t.modules_enabled}


@admin_router.put("/tenants/subscription")
async def update_subscription(
    body: SubscriptionUpdateIn,
    _: dict = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    t = await db.get(Tenant, body.tenant_id)
    if not t:
        raise HTTPException(404, "الشركة غير موجودة")
    t.plan = body.plan
    t.subscription_ends_at = body.ends_at
    await db.commit()
    return {"message": "تم تحديث بيانات الاشتراك", "plan": t.plan}


@admin_router.get("/analytics")
async def system_analytics(
    _: dict = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    """System-wide analytics for admin dashboard."""
    from app.models.all_models import User, Invoice

    total_tenants  = await db.scalar(select(func.count(Tenant.id)))
    active_tenants = await db.scalar(select(func.count(Tenant.id)).where(Tenant.is_active == True))
    total_users    = await db.scalar(select(func.count(User.id)).where(User.is_active == True))
    total_invoices = await db.scalar(select(func.count(Invoice.id)))

    by_plan = {}
    for plan in ["starter", "professional", "enterprise", "enterprise_plus"]:
        count = await db.scalar(select(func.count(Tenant.id)).where(Tenant.plan == plan, Tenant.is_active == True))
        by_plan[plan] = count

    return {
        "total_tenants": total_tenants,
        "active_tenants": active_tenants,
        "trial_tenants": total_tenants - active_tenants,
        "total_active_users": total_users,
        "total_invoices_all_tenants": total_invoices,
        "tenants_by_plan": by_plan,
    }
