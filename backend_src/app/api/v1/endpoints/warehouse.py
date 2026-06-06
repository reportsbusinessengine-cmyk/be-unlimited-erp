"""
Warehouse API — Products, Stock, Movements
GET    /warehouse/products           → list products with stock levels
POST   /warehouse/products           → add product
PUT    /warehouse/products/{id}      → update product
GET    /warehouse/stock              → stock overview (all warehouses)
POST   /warehouse/stock/adjust       → manual stock adjustment
POST   /warehouse/stock/transfer     → transfer between warehouses
GET    /warehouse/alerts             → low stock / critical items
GET    /warehouse/movements          → stock movement history
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from pydantic import BaseModel

from app.db.session import get_db
from app.models.all_models import Product, StockItem, AuditLog
from app.core.permissions import require_permission

router = APIRouter(prefix="/warehouse", tags=["Warehouse & Inventory"])


# ── Schemas ────────────────────────────────────────────────
class ProductIn(BaseModel):
    sku: str
    name: str
    name_ar: Optional[str] = None
    category: Optional[str] = None
    unit: str = "piece"
    cost_price: Decimal = Decimal("0")
    sale_price: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("14")
    reorder_level: int = 0
    barcode: Optional[str] = None

class StockAdjustIn(BaseModel):
    product_id: str
    warehouse_id: str
    quantity_change: Decimal     # positive = in, negative = out
    reason: str                  # "initial" | "correction" | "damage" | "return"
    notes: Optional[str] = None

class StockTransferIn(BaseModel):
    product_id: str
    from_warehouse_id: str
    to_warehouse_id: str
    quantity: Decimal
    notes: Optional[str] = None


# ── Products ───────────────────────────────────────────────
@router.get("/products")
async def list_products(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    low_stock_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict = Depends(require_permission("warehouse:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [Product.tenant_id == tid, Product.is_active == True]
    if category: filters.append(Product.category == category)
    if search:
        filters.append(or_(
            Product.name.ilike(f"%{search}%"),
            Product.sku.ilike(f"%{search}%"),
            Product.barcode.ilike(f"%{search}%"),
        ))

    result = await db.scalars(
        select(Product).where(and_(*filters))
        .order_by(Product.name)
        .offset((page - 1) * page_size).limit(page_size)
    )
    products = result.all()

    # Enrich with stock quantities
    output = []
    for p in products:
        stock_result = await db.scalars(
            select(StockItem).where(StockItem.product_id == p.id, StockItem.tenant_id == tid)
        )
        stock_items = stock_result.all()
        total_qty = sum(s.quantity for s in stock_items)
        reserved  = sum(s.reserved_qty for s in stock_items)
        available = total_qty - reserved

        # Filter low stock
        if low_stock_only and available > p.reorder_level:
            continue

        item = {
            "id": p.id, "sku": p.sku, "name": p.name, "name_ar": p.name_ar,
            "category": p.category, "unit": p.unit,
            "cost_price": float(p.cost_price), "sale_price": float(p.sale_price),
            "tax_rate": float(p.tax_rate), "reorder_level": p.reorder_level,
            "total_qty": float(total_qty), "reserved_qty": float(reserved),
            "available_qty": float(available),
            "stock_status": (
                "critical" if available <= 0 else
                "warning"  if available <= p.reorder_level else
                "ok"
            ),
        }
        output.append(item)

    return {"total": len(output), "page": page, "data": output}


@router.post("/products", status_code=201)
async def create_product(
    body: ProductIn,
    user: dict = Depends(require_permission("warehouse:create")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    exists = await db.scalar(select(Product).where(Product.tenant_id == tid, Product.sku == body.sku))
    if exists:
        raise HTTPException(409, f"الكود {body.sku} مستخدم مسبقاً")

    product = Product(tenant_id=tid, **body.model_dump())
    db.add(product)
    db.add(AuditLog(
        tenant_id=tid, user_id=user["user_id"],
        action="CREATE", module="warehouse", entity_type="Product"
    ))
    await db.commit()
    await db.refresh(product)
    return {"id": product.id, "sku": product.sku, "name": product.name}


@router.put("/products/{product_id}")
async def update_product(
    product_id: str,
    body: ProductIn,
    user: dict = Depends(require_permission("warehouse:update")),
    db: AsyncSession = Depends(get_db),
):
    p = await db.scalar(select(Product).where(Product.id == product_id, Product.tenant_id == user["tenant_id"]))
    if not p:
        raise HTTPException(404, "الصنف غير موجود")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    await db.commit()
    return {"message": "تم التحديث"}


# ── Stock Overview ─────────────────────────────────────────
@router.get("/stock")
async def stock_overview(
    warehouse_id: Optional[str] = Query(None),
    user: dict = Depends(require_permission("warehouse:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [StockItem.tenant_id == tid]
    if warehouse_id:
        filters.append(StockItem.warehouse_id == warehouse_id)

    result = await db.scalars(select(StockItem).where(and_(*filters)))
    items = result.all()

    total_value = Decimal("0")
    summary = []
    for s in items:
        product = await db.get(Product, s.product_id)
        if not product:
            continue
        val = s.quantity * product.cost_price
        total_value += val
        summary.append({
            "product_id": s.product_id, "sku": product.sku, "product_name": product.name,
            "warehouse_id": s.warehouse_id, "quantity": float(s.quantity),
            "reserved": float(s.reserved_qty), "available": float(s.quantity - s.reserved_qty),
            "unit": product.unit, "cost_price": float(product.cost_price),
            "stock_value": float(val),
        })

    return {"total_stock_value": float(total_value), "items": summary}


# ── Stock Adjust ───────────────────────────────────────────
@router.post("/stock/adjust")
async def adjust_stock(
    body: StockAdjustIn,
    user: dict = Depends(require_permission("warehouse:update")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    product = await db.scalar(select(Product).where(Product.id == body.product_id, Product.tenant_id == tid))
    if not product:
        raise HTTPException(404, "الصنف غير موجود")

    stock = await db.scalar(
        select(StockItem).where(
            StockItem.product_id == body.product_id,
            StockItem.warehouse_id == body.warehouse_id,
            StockItem.tenant_id == tid,
        )
    )
    if not stock:
        stock = StockItem(
            tenant_id=tid, product_id=body.product_id,
            warehouse_id=body.warehouse_id, quantity=Decimal("0"), reserved_qty=Decimal("0")
        )
        db.add(stock)

    new_qty = stock.quantity + body.quantity_change
    if new_qty < 0:
        raise HTTPException(400, f"الكمية الناتجة سالبة ({float(new_qty)}). تحقق من الكمية المدخلة")

    old_qty = stock.quantity
    stock.quantity = new_qty

    db.add(AuditLog(
        tenant_id=tid, user_id=user["user_id"],
        action="UPDATE", module="warehouse", entity_type="StockItem",
        entity_id=stock.id,
        changes={
            "product": product.sku,
            "warehouse": body.warehouse_id,
            "before": float(old_qty),
            "after": float(new_qty),
            "change": float(body.quantity_change),
            "reason": body.reason,
        }
    ))
    await db.commit()
    return {
        "product": product.name,
        "warehouse": body.warehouse_id,
        "quantity_before": float(old_qty),
        "quantity_after": float(new_qty),
        "change": float(body.quantity_change),
    }


# ── Stock Transfer ─────────────────────────────────────────
@router.post("/stock/transfer")
async def transfer_stock(
    body: StockTransferIn,
    user: dict = Depends(require_permission("warehouse:update")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]

    # Deduct from source
    src = await db.scalar(select(StockItem).where(
        StockItem.product_id == body.product_id,
        StockItem.warehouse_id == body.from_warehouse_id,
        StockItem.tenant_id == tid,
    ))
    if not src or src.quantity < body.quantity:
        raise HTTPException(400, "الكمية المتاحة في المستودع المصدر غير كافية")
    src.quantity -= body.quantity

    # Add to destination
    dst = await db.scalar(select(StockItem).where(
        StockItem.product_id == body.product_id,
        StockItem.warehouse_id == body.to_warehouse_id,
        StockItem.tenant_id == tid,
    ))
    if not dst:
        dst = StockItem(tenant_id=tid, product_id=body.product_id,
                        warehouse_id=body.to_warehouse_id, quantity=Decimal("0"), reserved_qty=Decimal("0"))
        db.add(dst)
    dst.quantity += body.quantity

    await db.commit()
    return {
        "message": "تم التحويل بنجاح",
        "from_warehouse": body.from_warehouse_id,
        "to_warehouse": body.to_warehouse_id,
        "quantity": float(body.quantity),
    }


# ── Low Stock Alerts ───────────────────────────────────────
@router.get("/alerts")
async def stock_alerts(
    user: dict = Depends(require_permission("warehouse:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    products = await db.scalars(select(Product).where(Product.tenant_id == tid, Product.is_active == True))
    alerts = []
    for p in products.all():
        total_qty = await db.scalar(
            select(func.coalesce(func.sum(StockItem.quantity), 0))
            .where(StockItem.product_id == p.id, StockItem.tenant_id == tid)
        ) or Decimal("0")

        if total_qty <= 0:
            alerts.append({"sku": p.sku, "name": p.name, "qty": float(total_qty),
                           "reorder": p.reorder_level, "level": "critical"})
        elif total_qty <= p.reorder_level:
            alerts.append({"sku": p.sku, "name": p.name, "qty": float(total_qty),
                           "reorder": p.reorder_level, "level": "warning"})

    alerts.sort(key=lambda a: (0 if a["level"] == "critical" else 1, a["qty"]))
    return {"count": len(alerts), "alerts": alerts}
