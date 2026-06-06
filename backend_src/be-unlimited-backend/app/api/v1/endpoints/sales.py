"""
Sales API — Invoices, Customers, Revenue
POST   /sales/invoices          → create invoice
GET    /sales/invoices          → list with filters + pagination
GET    /sales/invoices/{id}     → single invoice
PUT    /sales/invoices/{id}     → update
DELETE /sales/invoices/{id}     → cancel
POST   /sales/invoices/{id}/submit-eta → submit to Egypt Tax Authority
GET    /sales/dashboard         → sales KPIs
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from pydantic import BaseModel

from app.db.session import get_db
from app.models.all_models import Invoice, InvoiceLine, Party, Product, AuditLog
from app.core.permissions import require_permission

router = APIRouter(prefix="/sales", tags=["Sales"])


# ── Schemas ────────────────────────────────────────────────
class InvoiceLineIn(BaseModel):
    product_id: Optional[str] = None
    description: str
    quantity: Decimal
    unit_price: Decimal
    discount_pct: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("14")

class InvoiceIn(BaseModel):
    party_id: str
    issue_date: date
    due_date: Optional[date] = None
    notes: Optional[str] = None
    lines: List[InvoiceLineIn]

class InvoiceOut(BaseModel):
    id: str
    invoice_number: str
    party_id: str
    issue_date: date
    due_date: Optional[date]
    subtotal: Decimal
    discount: Decimal
    tax_amount: Decimal
    total: Decimal
    paid_amount: Decimal
    status: str
    eta_uuid: Optional[str]
    created_at: datetime
    model_config = {"from_attributes": True}


def _calc_lines(lines: List[InvoiceLineIn]):
    subtotal = Decimal("0")
    tax_total = Decimal("0")
    for ln in lines:
        base = ln.quantity * ln.unit_price
        disc = base * (ln.discount_pct / 100)
        net  = base - disc
        tax  = net * (ln.tax_rate / 100)
        subtotal += net
        tax_total += tax
    return subtotal, tax_total


async def _next_invoice_number(db: AsyncSession, tenant_id: str) -> str:
    count = await db.scalar(
        select(func.count()).where(Invoice.tenant_id == tenant_id)
    )
    year = datetime.now().year
    return f"INV-{year}-{(count or 0) + 1:05d}"


# ── Create Invoice ─────────────────────────────────────────
@router.post("/invoices", status_code=201)
async def create_invoice(
    body: InvoiceIn,
    user: dict = Depends(require_permission("sales:create")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]

    # Validate party belongs to tenant
    party = await db.scalar(select(Party).where(Party.id == body.party_id, Party.tenant_id == tid))
    if not party:
        raise HTTPException(404, "العميل غير موجود")

    subtotal, tax_amount = _calc_lines(body.lines)
    total = subtotal + tax_amount

    inv = Invoice(
        tenant_id=tid,
        invoice_number=await _next_invoice_number(db, tid),
        invoice_type="sale",
        party_id=body.party_id,
        issue_date=body.issue_date,
        due_date=body.due_date,
        subtotal=subtotal,
        discount=Decimal("0"),
        tax_amount=tax_amount,
        total=total,
        status="draft",
        notes=body.notes,
        created_by=user["user_id"],
    )
    db.add(inv)
    await db.flush()

    for ln in body.lines:
        base = ln.quantity * ln.unit_price
        disc = base * (ln.discount_pct / 100)
        net  = base - disc
        tax  = net * (ln.tax_rate / 100)
        db.add(InvoiceLine(
            invoice_id=inv.id,
            product_id=ln.product_id,
            description=ln.description,
            quantity=ln.quantity,
            unit_price=ln.unit_price,
            discount_pct=ln.discount_pct,
            tax_rate=ln.tax_rate,
            line_total=net + tax,
        ))

    db.add(AuditLog(
        tenant_id=tid, user_id=user["user_id"],
        action="CREATE", module="sales", entity_type="Invoice", entity_id=inv.id
    ))
    await db.commit()
    await db.refresh(inv)
    return inv


# ── List Invoices ──────────────────────────────────────────
@router.get("/invoices")
async def list_invoices(
    status: Optional[str] = Query(None),
    party_id: Optional[str] = Query(None),
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(require_permission("sales:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [Invoice.tenant_id == tid, Invoice.invoice_type == "sale"]
    if status:      filters.append(Invoice.status == status)
    if party_id:    filters.append(Invoice.party_id == party_id)
    if from_date:   filters.append(Invoice.issue_date >= from_date)
    if to_date:     filters.append(Invoice.issue_date <= to_date)

    total_count = await db.scalar(select(func.count()).where(and_(*filters)))
    result = await db.scalars(
        select(Invoice).where(and_(*filters))
        .order_by(Invoice.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    invoices = result.all()

    return {
        "total": total_count,
        "page": page,
        "page_size": page_size,
        "pages": -(-total_count // page_size),
        "data": [InvoiceOut.model_validate(i) for i in invoices],
    }


# ── Get Single Invoice ─────────────────────────────────────
@router.get("/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: str,
    user: dict = Depends(require_permission("sales:read")),
    db: AsyncSession = Depends(get_db),
):
    inv = await db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == user["tenant_id"])
    )
    if not inv:
        raise HTTPException(404, "الفاتورة غير موجودة")
    return inv


# ── Issue Invoice (change draft → issued) ──────────────────
@router.post("/invoices/{invoice_id}/issue")
async def issue_invoice(
    invoice_id: str,
    user: dict = Depends(require_permission("sales:update")),
    db: AsyncSession = Depends(get_db),
):
    inv = await db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == user["tenant_id"])
    )
    if not inv:
        raise HTTPException(404, "الفاتورة غير موجودة")
    if inv.status != "draft":
        raise HTTPException(400, f"لا يمكن إصدار فاتورة بحالة: {inv.status}")
    inv.status = "issued"
    db.add(AuditLog(
        tenant_id=user["tenant_id"], user_id=user["user_id"],
        action="UPDATE", module="sales", entity_type="Invoice", entity_id=inv.id,
        changes={"status": {"before": "draft", "after": "issued"}}
    ))
    await db.commit()
    return {"message": "تم إصدار الفاتورة", "status": "issued"}


# ── Submit to Egypt Tax Authority (E-Invoice) ──────────────
@router.post("/invoices/{invoice_id}/submit-eta")
async def submit_to_eta(
    invoice_id: str,
    user: dict = Depends(require_permission("einvoice:create")),
    db: AsyncSession = Depends(get_db),
):
    """
    Submit invoice to Egypt Tax Authority (ETA) e-invoicing system.
    Requires ETA_CLIENT_ID and ETA_CLIENT_SECRET in .env
    Full implementation requires Egypt ETA SDK integration.
    """
    inv = await db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == user["tenant_id"])
    )
    if not inv:
        raise HTTPException(404, "الفاتورة غير موجودة")
    if inv.status not in ("issued", "draft"):
        raise HTTPException(400, "حالة الفاتورة لا تسمح بالإرسال")

    # TODO: integrate with ETA API
    # eta_client = ETAClient(settings.ETA_CLIENT_ID, settings.ETA_CLIENT_SECRET)
    # result = await eta_client.submit(invoice_payload)
    # inv.eta_uuid = result["uuid"]
    # inv.eta_status = result["status"]

    return {
        "message": "سيتم إرسال الفاتورة لمنظومة الفاتورة الإلكترونية",
        "invoice_id": invoice_id,
        "note": "يتطلب ربط ETA_CLIENT_ID و ETA_CLIENT_SECRET",
    }


# ── Sales Dashboard KPIs ───────────────────────────────────
@router.get("/dashboard")
async def sales_dashboard(
    user: dict = Depends(require_permission("sales:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    today = date.today()
    first_of_month = today.replace(day=1)

    total_month = await db.scalar(
        select(func.coalesce(func.sum(Invoice.total), 0)).where(
            Invoice.tenant_id == tid,
            Invoice.invoice_type == "sale",
            Invoice.issue_date >= first_of_month,
            Invoice.status.in_(["issued", "paid"]),
        )
    )
    total_invoices = await db.scalar(
        select(func.count()).where(
            Invoice.tenant_id == tid,
            Invoice.invoice_type == "sale",
            Invoice.issue_date == today,
        )
    )
    overdue = await db.scalar(
        select(func.count()).where(
            Invoice.tenant_id == tid,
            Invoice.invoice_type == "sale",
            Invoice.due_date < today,
            Invoice.status == "issued",
        )
    )

    return {
        "revenue_this_month": float(total_month),
        "invoices_today": total_invoices,
        "overdue_invoices": overdue,
    }
