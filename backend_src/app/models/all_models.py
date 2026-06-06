"""
Database Models — SQLAlchemy ORM
==================================
Multi-tenant: every table has tenant_id for complete data isolation.
UUID primary keys for security (no guessable sequential IDs).
"""

import uuid
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import (
    String, Boolean, DateTime, Date, Numeric, Integer, Text,
    ForeignKey, Enum as SAEnum, JSON, UniqueConstraint, Index
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.session import Base


def gen_uuid() -> str:
    return str(uuid.uuid4())


# ── TENANT (SaaS Company) ──────────────────────────────────
class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)  # subdomain
    sector: Mapped[str] = mapped_column(String(100))   # hospital | construction | factory …
    plan: Mapped[str] = mapped_column(String(50), default="starter")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    subscription_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    modules_enabled: Mapped[dict] = mapped_column(JSON, default=dict)  # {"sales": True, ...}
    max_users: Mapped[int] = mapped_column(Integer, default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relations
    users: Mapped[List["User"]] = relationship(back_populates="tenant", cascade="all, delete")
    branches: Mapped[List["Branch"]] = relationship(back_populates="tenant")


# ── BRANCH ─────────────────────────────────────────────────
class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100))
    address: Mapped[Optional[str]] = mapped_column(Text)
    phone: Mapped[Optional[str]] = mapped_column(String(20))
    is_main: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    tenant: Mapped["Tenant"] = relationship(back_populates="branches")


# ── USER ───────────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "username", name="uq_tenant_username"),
        UniqueConstraint("tenant_id", "email", name="uq_tenant_email"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    branch_id: Mapped[Optional[str]] = mapped_column(ForeignKey("branches.id"))
    username: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(200), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(300), nullable=False)  # bcrypt
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(50), default="viewer")
    avatar: Mapped[Optional[str]] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)  # brute-force protection
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    tenant: Mapped["Tenant"] = relationship(back_populates="users")
    refresh_tokens: Mapped[List["RefreshToken"]] = relationship(back_populates="user", cascade="all, delete")
    audit_logs: Mapped[List["AuditLog"]] = relationship(back_populates="user")


# ── REFRESH TOKENS (for revocation) ───────────────────────
class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(300), unique=True)  # hash of the token
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    device_info: Mapped[Optional[str]] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="refresh_tokens")


# ── AUDIT LOG ─────────────────────────────────────────────
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(100))       # CREATE | UPDATE | DELETE | LOGIN
    module: Mapped[str] = mapped_column(String(100))       # sales | hr | warehouse …
    entity_type: Mapped[str] = mapped_column(String(100))  # Invoice | Employee …
    entity_id: Mapped[Optional[str]] = mapped_column(String(36))
    changes: Mapped[Optional[dict]] = mapped_column(JSON)  # before/after
    ip_address: Mapped[Optional[str]] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[Optional["User"]] = relationship(back_populates="audit_logs")


# ── PRODUCT / INVENTORY ────────────────────────────────────
class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(300))
    name_ar: Mapped[Optional[str]] = mapped_column(String(300))
    category: Mapped[Optional[str]] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(50), default="piece")
    cost_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    sale_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=14)  # 14% VAT Egypt
    reorder_level: Mapped[int] = mapped_column(Integer, default=0)
    barcode: Mapped[Optional[str]] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    stock_items: Mapped[List["StockItem"]] = relationship(back_populates="product")
    __table_args__ = (UniqueConstraint("tenant_id", "sku", name="uq_tenant_sku"),)


class StockItem(Base):
    __tablename__ = "stock_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    warehouse_id: Mapped[str] = mapped_column(String(36))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    reserved_qty: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())

    product: Mapped["Product"] = relationship(back_populates="stock_items")

    @property
    def available(self) -> Decimal:
        return self.quantity - self.reserved_qty


# ── CUSTOMER / SUPPLIER ────────────────────────────────────
class Party(Base):
    """Unified model for customers and suppliers (party_type distinguishes)."""
    __tablename__ = "parties"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    party_type: Mapped[str] = mapped_column(String(20))  # customer | supplier | both
    name: Mapped[str] = mapped_column(String(300))
    name_ar: Mapped[Optional[str]] = mapped_column(String(300))
    tax_id: Mapped[Optional[str]] = mapped_column(String(50))    # رقم ضريبي
    national_id: Mapped[Optional[str]] = mapped_column(String(50))
    phone: Mapped[Optional[str]] = mapped_column(String(20))
    email: Mapped[Optional[str]] = mapped_column(String(200))
    address: Mapped[Optional[str]] = mapped_column(Text)
    city: Mapped[Optional[str]] = mapped_column(String(100))
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ── INVOICE (Sales + Purchase) ─────────────────────────────
class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36))
    invoice_number: Mapped[str] = mapped_column(String(50))
    invoice_type: Mapped[str] = mapped_column(String(20))   # sale | purchase | credit_note
    party_id: Mapped[str] = mapped_column(ForeignKey("parties.id"))
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[Optional[date]] = mapped_column(Date)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    discount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    currency: Mapped[str] = mapped_column(String(3), default="EGP")
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft|issued|paid|overdue|cancelled
    eta_uuid: Mapped[Optional[str]] = mapped_column(String(100))  # Egypt e-invoice UUID
    eta_status: Mapped[Optional[str]] = mapped_column(String(50))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[str]] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())

    party: Mapped["Party"] = relationship()
    lines: Mapped[List["InvoiceLine"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("tenant_id", "invoice_number", name="uq_tenant_invoice"),)


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"))
    product_id: Mapped[Optional[str]] = mapped_column(ForeignKey("products.id"))
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=14)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    invoice: Mapped["Invoice"] = relationship(back_populates="lines")


# ── EMPLOYEE ───────────────────────────────────────────────
class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36))
    emp_code: Mapped[str] = mapped_column(String(50))
    full_name: Mapped[str] = mapped_column(String(300))
    national_id: Mapped[Optional[str]] = mapped_column(String(20))
    department: Mapped[Optional[str]] = mapped_column(String(100))
    position: Mapped[Optional[str]] = mapped_column(String(100))
    hire_date: Mapped[date] = mapped_column(Date)
    base_salary: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    housing_allowance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    transport_allowance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    status: Mapped[str] = mapped_column(String(20), default="active")   # active | leave | terminated
    phone: Mapped[Optional[str]] = mapped_column(String(20))
    email: Mapped[Optional[str]] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("tenant_id", "emp_code", name="uq_tenant_emp"),)


# ── VEHICLE / FLEET ────────────────────────────────────────
class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    vehicle_code: Mapped[str] = mapped_column(String(50))
    plate_number: Mapped[str] = mapped_column(String(30))
    vehicle_type: Mapped[str] = mapped_column(String(100))
    driver_id: Mapped[Optional[str]] = mapped_column(ForeignKey("employees.id"))
    fuel_type: Mapped[str] = mapped_column(String(30), default="diesel")
    status: Mapped[str] = mapped_column(String(30), default="idle")   # active | maintenance | idle
    current_area: Mapped[Optional[str]] = mapped_column(String(200))
    gps_lat: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    gps_lng: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    last_maintenance: Mapped[Optional[date]] = mapped_column(Date)
    next_maintenance: Mapped[Optional[date]] = mapped_column(Date)
    odometer_km: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ── PURCHASE ORDER ─────────────────────────────────────────
class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    po_number: Mapped[str] = mapped_column(String(50))
    supplier_id: Mapped[str] = mapped_column(ForeignKey("parties.id"))
    warehouse_id: Mapped[Optional[str]] = mapped_column(String(36))
    order_date: Mapped[date] = mapped_column(Date)
    expected_date: Mapped[Optional[date]] = mapped_column(Date)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft|pending|approved|received|cancelled
    approved_by: Mapped[Optional[str]] = mapped_column(String(36))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[str]] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    supplier: Mapped["Party"] = relationship()
    lines: Mapped[List["PurchaseOrderLine"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    order_id: Mapped[str] = mapped_column(ForeignKey("purchase_orders.id"))
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    received_qty: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    order: Mapped["PurchaseOrder"] = relationship(back_populates="lines")


# ── SUBSCRIPTION (SaaS billing) ────────────────────────────
class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), unique=True)
    plan: Mapped[str] = mapped_column(String(50))
    monthly_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    billing_cycle: Mapped[str] = mapped_column(String(20), default="monthly")  # monthly | annual
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | cancelled | expired

    tenant: Mapped["Tenant"] = relationship()
