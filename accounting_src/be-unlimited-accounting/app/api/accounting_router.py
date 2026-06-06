"""
Accounting API — كل الـ Endpoints المحاسبية
=============================================
Chart of Accounts  → CRUD شجرة الحسابات
Journal Entries    → قيود يدوية + ترحيل
Trial Balance      → ميزان المراجعة
P&L Statement      → قائمة الدخل
Balance Sheet      → المركز المالي
Account Ledger     → كشف حساب
Aging Report       → أعمار الديون
Auto-Post          → ترحيل تلقائي من المستندات
"""

from datetime import datetime, date, timezone
from decimal import Decimal
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from pydantic import BaseModel, model_validator

from app.db.session import get_db
from app.models.accounting_models import (
    Account, JournalEntry, JournalLine, CostCenter, FiscalPeriod
)
from app.core.permissions import require_permission
from app.accounting.engine.posting_engine import PostingEngine, PostingLine
from app.accounting.engine.chart_of_accounts import DEFAULT_CHART_OF_ACCOUNTS, SYSTEM_ACCOUNTS
from app.accounting.statements.financial_statements import FinancialStatementsEngine

router = APIRouter(prefix="/accounting", tags=["Accounting & Finance"])


# ── Schemas ────────────────────────────────────────────────
class AccountCreateIn(BaseModel):
    code: str
    name_ar: str
    name_en: Optional[str] = None
    account_type: str
    category: Optional[str] = None
    parent_id: Optional[str] = None
    is_posting: bool = True
    opening_balance: Decimal = Decimal("0")
    notes: Optional[str] = None

    @model_validator(mode="after")
    def validate_type(self):
        valid = {"asset","liability","equity","revenue","expense","cogs"}
        if self.account_type not in valid:
            raise ValueError(f"account_type يجب أن يكون: {valid}")
        return self

class JournalLineIn(BaseModel):
    account_code: str
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    description: Optional[str] = None
    party_id: Optional[str] = None
    party_type: Optional[str] = None
    cost_center_id: Optional[str] = None
    reference: Optional[str] = None

class JournalEntryIn(BaseModel):
    entry_date: datetime
    description: str
    reference: Optional[str] = None
    lines: List[JournalLineIn]
    branch_id: Optional[str] = None
    cost_center_id: Optional[str] = None

    @model_validator(mode="after")
    def validate_balance(self):
        total_dr = sum(l.debit for l in self.lines)
        total_cr = sum(l.credit for l in self.lines)
        if abs(total_dr - total_cr) > Decimal("0.01"):
            raise ValueError(f"القيد غير متوازن: المدين {total_dr} ≠ الدائن {total_cr}")
        return self


# ══════════════════════════════════════════════════════════
#  CHART OF ACCOUNTS
# ══════════════════════════════════════════════════════════

@router.post("/setup/default-coa", status_code=201)
async def create_default_coa(
    user: dict = Depends(require_permission("accounts:create")),
    db: AsyncSession = Depends(get_db),
):
    """
    إنشاء شجرة الحسابات الافتراضية لشركة جديدة.
    تُستدعى مرة واحدة عند تسجيل الشركة.
    """
    tid = user["tenant_id"]
    existing = await db.scalar(
        select(func.count(Account.id)).where(Account.tenant_id == tid)
    )
    if existing and existing > 0:
        raise HTTPException(409, "شجرة الحسابات موجودة مسبقاً")

    code_to_id = {}
    created = 0

    for acc_data in DEFAULT_CHART_OF_ACCOUNTS:
        parent_id = None
        if "parent" in acc_data:
            parent_id = code_to_id.get(acc_data["parent"])

        account = Account(
            tenant_id=tid,
            code=acc_data["code"],
            name_ar=acc_data["name_ar"],
            name_en=acc_data.get("name_en"),
            account_type=acc_data["type"],
            category=acc_data.get("category"),
            is_posting=acc_data.get("is_posting", True),
            level=acc_data.get("level", 1),
            parent_id=parent_id,
        )
        db.add(account)
        await db.flush()
        code_to_id[acc_data["code"]] = account.id
        created += 1

    await db.commit()
    return {"message": f"تم إنشاء {created} حساب في شجرة الحسابات", "count": created}


@router.get("/accounts")
async def list_accounts(
    account_type: Optional[str] = Query(None),
    is_posting: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [Account.tenant_id == tid, Account.is_active == True]
    if account_type: filters.append(Account.account_type == account_type)
    if is_posting is not None: filters.append(Account.is_posting == is_posting)
    if search: filters.append(
        Account.name_ar.ilike(f"%{search}%") | Account.code.ilike(f"%{search}%")
    )

    result = await db.scalars(
        select(Account).where(and_(*filters)).order_by(Account.code)
    )
    accounts = result.all()
    return [
        {
            "id": a.id, "code": a.code, "name_ar": a.name_ar, "name_en": a.name_en,
            "account_type": a.account_type, "category": a.category,
            "is_posting": a.is_posting, "level": a.level, "parent_id": a.parent_id,
            "normal_balance": a.normal_balance,
        }
        for a in accounts
    ]


@router.post("/accounts", status_code=201)
async def create_account(
    body: AccountCreateIn,
    user: dict = Depends(require_permission("accounts:create")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    exists = await db.scalar(
        select(Account).where(Account.tenant_id == tid, Account.code == body.code)
    )
    if exists:
        raise HTTPException(409, f"الكود {body.code} مستخدم مسبقاً")

    account = Account(tenant_id=tid, **body.model_dump())
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return {"id": account.id, "code": account.code, "name_ar": account.name_ar}


# ══════════════════════════════════════════════════════════
#  JOURNAL ENTRIES
# ══════════════════════════════════════════════════════════

@router.post("/journal-entries", status_code=201)
async def create_journal_entry(
    body: JournalEntryIn,
    user: dict = Depends(require_permission("accounts:create")),
    db: AsyncSession = Depends(get_db),
):
    """إنشاء قيد يدوي — يتطلب مراجعة قبل الترحيل"""
    engine = PostingEngine(db, user["tenant_id"])
    lines = [PostingLine(**ln.model_dump()) for ln in body.lines]

    result = await engine.post_manual_entry(
        lines=lines,
        description=body.description,
        entry_date=body.entry_date,
        reference=body.reference,
        created_by=user["user_id"],
        auto_post=False,
    )
    await db.commit()
    return result


@router.post("/journal-entries/{entry_id}/post")
async def post_journal_entry(
    entry_id: str,
    user: dict = Depends(require_permission("accounts:update")),
    db: AsyncSession = Depends(get_db),
):
    """ترحيل قيد من draft إلى posted"""
    entry = await db.scalar(
        select(JournalEntry).where(
            JournalEntry.id == entry_id,
            JournalEntry.tenant_id == user["tenant_id"]
        )
    )
    if not entry:
        raise HTTPException(404, "القيد غير موجود")
    if entry.status != "draft":
        raise HTTPException(400, f"القيد بحالة '{entry.status}' لا يمكن ترحيله")

    entry.status = "posted"
    entry.posted_by = user["user_id"]
    entry.posted_at = datetime.now(timezone.utc)
    await db.commit()
    return {"message": "تم ترحيل القيد", "entry_number": entry.entry_number}


@router.post("/journal-entries/{entry_id}/reverse")
async def reverse_entry(
    entry_id: str,
    reason: str = Query(..., description="سبب العكس"),
    reversal_date: Optional[datetime] = Query(None),
    user: dict = Depends(require_permission("accounts:update")),
    db: AsyncSession = Depends(get_db),
):
    """عكس قيد مرحّل — Reversing Entry"""
    engine = PostingEngine(db, user["tenant_id"])
    rev_date = reversal_date or datetime.now(timezone.utc)
    result = await engine.reverse_entry(
        entry_id=entry_id,
        reversal_date=rev_date,
        reason=reason,
        created_by=user["user_id"],
    )
    await db.commit()
    return result


@router.get("/journal-entries")
async def list_journal_entries(
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
    entry_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=200),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [JournalEntry.tenant_id == tid]
    if from_date: filters.append(JournalEntry.entry_date >= datetime.combine(from_date, datetime.min.time()))
    if to_date:   filters.append(JournalEntry.entry_date <= datetime.combine(to_date, datetime.max.time()))
    if entry_type: filters.append(JournalEntry.entry_type == entry_type)
    if status: filters.append(JournalEntry.status == status)

    total = await db.scalar(select(func.count()).where(and_(*filters)))
    result = await db.scalars(
        select(JournalEntry).where(and_(*filters))
        .order_by(JournalEntry.entry_date.desc(), JournalEntry.entry_number.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    entries = result.all()

    return {
        "total": total, "page": page,
        "data": [{
            "id": e.id, "entry_number": e.entry_number,
            "entry_date": str(e.entry_date.date()),
            "entry_type": e.entry_type,
            "description": e.description,
            "total_debit": float(e.total_debit),
            "total_credit": float(e.total_credit),
            "status": e.status,
            "reference": e.reference,
            "created_by": e.created_by,
        } for e in entries]
    }


# ══════════════════════════════════════════════════════════
#  FINANCIAL STATEMENTS
# ══════════════════════════════════════════════════════════

@router.get("/reports/trial-balance")
async def trial_balance(
    from_date: date = Query(...),
    to_date: date = Query(...),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """ميزان المراجعة"""
    engine = FinancialStatementsEngine(db, user["tenant_id"])
    tz = timezone.utc
    return await engine.trial_balance(
        from_date=datetime.combine(from_date, datetime.min.time()).replace(tzinfo=tz),
        to_date=datetime.combine(to_date, datetime.max.time()).replace(tzinfo=tz),
    )


@router.get("/reports/profit-loss")
async def profit_and_loss(
    from_date: date = Query(...),
    to_date: date = Query(...),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """قائمة الدخل (الأرباح والخسائر)"""
    engine = FinancialStatementsEngine(db, user["tenant_id"])
    tz = timezone.utc
    return await engine.profit_and_loss(
        from_date=datetime.combine(from_date, datetime.min.time()).replace(tzinfo=tz),
        to_date=datetime.combine(to_date, datetime.max.time()).replace(tzinfo=tz),
    )


@router.get("/reports/balance-sheet")
async def balance_sheet(
    as_of_date: date = Query(...),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """المركز المالي (الميزانية العمومية)"""
    engine = FinancialStatementsEngine(db, user["tenant_id"])
    tz = timezone.utc
    return await engine.balance_sheet(
        as_of_date=datetime.combine(as_of_date, datetime.max.time()).replace(tzinfo=tz)
    )


@router.get("/reports/account-ledger")
async def account_ledger(
    account_code: str = Query(...),
    from_date: date = Query(...),
    to_date: date = Query(...),
    party_id: Optional[str] = Query(None),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """كشف حساب (الأستاذ العام)"""
    engine = FinancialStatementsEngine(db, user["tenant_id"])
    tz = timezone.utc
    return await engine.account_ledger(
        account_code=account_code,
        from_date=datetime.combine(from_date, datetime.min.time()).replace(tzinfo=tz),
        to_date=datetime.combine(to_date, datetime.max.time()).replace(tzinfo=tz),
        party_id=party_id,
    )


@router.get("/reports/aging")
async def aging_report(
    party_type: str = Query(..., description="customer أو supplier"),
    as_of_date: date = Query(...),
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """تقرير أعمار الديون"""
    if party_type not in ("customer", "supplier"):
        raise HTTPException(400, "party_type يجب أن يكون customer أو supplier")
    engine = FinancialStatementsEngine(db, user["tenant_id"])
    tz = timezone.utc
    return await engine.aging_report(
        party_type=party_type,
        as_of_date=datetime.combine(as_of_date, datetime.max.time()).replace(tzinfo=tz),
    )


# ══════════════════════════════════════════════════════════
#  AUTO-POST TRIGGERS (من المستندات)
# ══════════════════════════════════════════════════════════

@router.post("/post/invoice/{invoice_id}")
async def auto_post_invoice(
    invoice_id: str,
    cogs_amount: Decimal = Query(Decimal("0"), description="تكلفة المبيعات"),
    user: dict = Depends(require_permission("accounts:create")),
    db: AsyncSession = Depends(get_db),
):
    """ترحيل فاتورة مبيعات تلقائياً"""
    from app.models.all_models import Invoice
    invoice = await db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == user["tenant_id"])
    )
    if not invoice:
        raise HTTPException(404, "الفاتورة غير موجودة")
    if invoice.invoice_type != "sale":
        raise HTTPException(400, "هذه ليست فاتورة مبيعات")

    engine = PostingEngine(db, user["tenant_id"])
    result = await engine.post_sales_invoice(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        customer_id=invoice.party_id,
        subtotal=invoice.subtotal,
        tax_amount=invoice.tax_amount,
        total=invoice.total,
        cogs_amount=cogs_amount,
        entry_date=datetime.now(timezone.utc),
        created_by=user["user_id"],
    )
    await db.commit()
    return result


@router.post("/post/payroll")
async def auto_post_payroll(
    period_name: str = Query(...),
    total_gross: Decimal = Query(...),
    total_si_employee: Decimal = Query(...),
    total_si_employer: Decimal = Query(...),
    total_income_tax: Decimal = Query(...),
    total_net: Decimal = Query(...),
    user: dict = Depends(require_permission("payroll:create")),
    db: AsyncSession = Depends(get_db),
):
    """ترحيل قيد الرواتب تلقائياً"""
    engine = PostingEngine(db, user["tenant_id"])
    result = await engine.post_payroll(
        period_name=period_name,
        total_gross=total_gross,
        total_social_insurance_employee=total_si_employee,
        total_social_insurance_employer=total_si_employer,
        total_income_tax=total_income_tax,
        total_net=total_net,
        entry_date=datetime.now(timezone.utc),
        created_by=user["user_id"],
    )
    await db.commit()
    return result


# ══════════════════════════════════════════════════════════
#  FISCAL PERIODS
# ══════════════════════════════════════════════════════════

@router.get("/periods")
async def list_periods(
    user: dict = Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.scalars(
        select(FiscalPeriod)
        .where(FiscalPeriod.tenant_id == user["tenant_id"])
        .order_by(FiscalPeriod.start_date.desc())
    )
    periods = result.all()
    return [{
        "id": p.id, "name": p.name, "type": p.period_type,
        "start": str(p.start_date.date()), "end": str(p.end_date.date()),
        "is_closed": p.is_closed,
    } for p in periods]


@router.post("/periods/{period_id}/close")
async def close_period(
    period_id: str,
    user: dict = Depends(require_permission("accounts:update")),
    db: AsyncSession = Depends(get_db),
):
    """إقفال فترة مالية — بعد الإقفال لا يمكن الترحيل فيها"""
    period = await db.scalar(
        select(FiscalPeriod).where(
            FiscalPeriod.id == period_id,
            FiscalPeriod.tenant_id == user["tenant_id"]
        )
    )
    if not period:
        raise HTTPException(404, "الفترة غير موجودة")
    if period.is_closed:
        raise HTTPException(400, "الفترة مقفلة مسبقاً")

    period.is_closed = True
    period.closed_at = datetime.now(timezone.utc)
    period.closed_by = user["user_id"]
    await db.commit()
    return {"message": f"تم إقفال الفترة: {period.name}"}
