"""
Chart of Accounts — شجرة الحسابات
=====================================
Double-Entry accounting — كل قيد له جانب مدين وجانب دائن
الميزان دايماً: مجموع المدين = مجموع الدائن

هيكل الحسابات:
1xxx — الأصول         (Assets)
2xxx — الخصوم         (Liabilities)
3xxx — حقوق الملكية   (Equity)
4xxx — الإيرادات      (Revenue)
5xxx — المصروفات      (Expenses)
6xxx — تكلفة المبيعات (COGS)
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional, List
from enum import Enum
from sqlalchemy import (
    String, Boolean, DateTime, Numeric, Integer,
    ForeignKey, Text, UniqueConstraint, CheckConstraint, Index
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.session import Base


def gen_uuid() -> str:
    return str(uuid.uuid4())


# ── Account Types ──────────────────────────────────────────
class AccountType(str, Enum):
    ASSET     = "asset"       # أصول      — رصيد طبيعي: مدين
    LIABILITY = "liability"   # خصوم      — رصيد طبيعي: دائن
    EQUITY    = "equity"      # ملكية     — رصيد طبيعي: دائن
    REVENUE   = "revenue"     # إيرادات   — رصيد طبيعي: دائن
    EXPENSE   = "expense"     # مصروفات   — رصيد طبيعي: مدين
    COGS      = "cogs"        # تكلفة مبيعات — رصيد طبيعي: مدين

# رصيد الحساب الطبيعي (Normal Balance)
NORMAL_BALANCE = {
    AccountType.ASSET:     "debit",
    AccountType.LIABILITY: "credit",
    AccountType.EQUITY:    "credit",
    AccountType.REVENUE:   "credit",
    AccountType.EXPENSE:   "debit",
    AccountType.COGS:      "debit",
}

class AccountCategory(str, Enum):
    # Assets
    CURRENT_ASSET    = "current_asset"
    FIXED_ASSET      = "fixed_asset"
    BANK             = "bank"
    CASH             = "cash"
    RECEIVABLE       = "receivable"
    INVENTORY        = "inventory"
    # Liabilities
    CURRENT_LIABILITY = "current_liability"
    LONG_TERM_LIABILITY = "long_term_liability"
    PAYABLE          = "payable"
    TAX_PAYABLE      = "tax_payable"
    # Equity
    CAPITAL          = "capital"
    RETAINED_EARNINGS = "retained_earnings"
    # Revenue / Expense
    SALES_REVENUE    = "sales_revenue"
    OTHER_REVENUE    = "other_revenue"
    OPERATING_EXPENSE = "operating_expense"
    SALARY_EXPENSE   = "salary_expense"
    TAX_EXPENSE      = "tax_expense"
    DEPRECIATION     = "depreciation"


# ── Account Model ──────────────────────────────────────────
class Account(Base):
    """
    شجرة الحسابات — Chart of Accounts
    يدعم حسابات متعددة المستويات (hierarchy)
    """
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_tenant_account_code"),
        Index("ix_accounts_tenant_type", "tenant_id", "account_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # كود الحساب (مثل 1110 للصندوق)
    code: Mapped[str] = mapped_column(String(20), nullable=False)

    # اسم الحساب
    name_ar: Mapped[str] = mapped_column(String(300), nullable=False)
    name_en: Mapped[Optional[str]] = mapped_column(String(300))

    # نوع الحساب
    account_type: Mapped[str] = mapped_column(String(30), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(50))

    # الحساب الأب (للشجرة)
    parent_id: Mapped[Optional[str]] = mapped_column(ForeignKey("accounts.id"))
    level: Mapped[int] = mapped_column(Integer, default=1)  # 1=رئيسي, 2=فرعي, 3=تفصيلي

    # هل يقبل قيوداً مباشرة؟ (الحسابات الرئيسية لا تقبل)
    is_posting: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # رصيد افتتاحي
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)

    # مرتبط بعملة معينة؟
    currency: Mapped[str] = mapped_column(String(3), default="EGP")

    # ربط بحسابات خاصة (مثل حساب الضريبة لكل مورد)
    tax_id: Mapped[Optional[str]] = mapped_column(String(36))

    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relations
    parent: Mapped[Optional["Account"]] = relationship("Account", remote_side="Account.id", back_populates="children")
    children: Mapped[List["Account"]] = relationship("Account", back_populates="parent")
    journal_lines: Mapped[List["JournalLine"]] = relationship(back_populates="account")

    @property
    def normal_balance(self) -> str:
        return NORMAL_BALANCE.get(AccountType(self.account_type), "debit")


# ── Journal Entry (القيد اليومي) ───────────────────────────
class JournalEntry(Base):
    """
    القيد اليومي — Journal Entry
    قاعدة القيد المزدوج: مجموع المدين = مجموع الدائن
    القيود محمية من التعديل (Immutable) بعد الترحيل
    """
    __tablename__ = "journal_entries"
    __table_args__ = (
        Index("ix_je_tenant_date", "tenant_id", "entry_date"),
        Index("ix_je_reference", "tenant_id", "reference"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36))
    cost_center_id: Mapped[Optional[str]] = mapped_column(String(36))

    # رقم القيد (تسلسلي)
    entry_number: Mapped[str] = mapped_column(String(30), nullable=False)

    # تاريخ القيد
    entry_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # نوع القيد
    entry_type: Mapped[str] = mapped_column(String(30), default="manual")
    # manual | auto_invoice | auto_purchase | auto_payroll
    # auto_stock | auto_payment | reversal | opening

    # المصدر (ربط بالمستند الأصلي)
    source_type: Mapped[Optional[str]] = mapped_column(String(50))   # Invoice | PurchaseOrder | Payroll
    source_id: Mapped[Optional[str]] = mapped_column(String(36))

    # مرجع خارجي
    reference: Mapped[Optional[str]] = mapped_column(String(200))

    # الوصف
    description: Mapped[str] = mapped_column(String(500))
    description_ar: Mapped[Optional[str]] = mapped_column(String(500))

    # الإجمالي (للتحقق السريع)
    total_debit: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    total_credit: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)

    currency: Mapped[str] = mapped_column(String(3), default="EGP")
    exchange_rate: Mapped[Decimal] = mapped_column(Numeric(10, 6), default=1)

    # حالة القيد
    status: Mapped[str] = mapped_column(String(20), default="draft")
    # draft → posted → reversed

    # قيد عكسي؟
    is_reversal: Mapped[bool] = mapped_column(Boolean, default=False)
    reversed_entry_id: Mapped[Optional[str]] = mapped_column(ForeignKey("journal_entries.id"))

    # بيانات الإنشاء
    created_by: Mapped[Optional[str]] = mapped_column(String(36))
    posted_by: Mapped[Optional[str]] = mapped_column(String(36))
    posted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relations
    lines: Mapped[List["JournalLine"]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    reversed_entry: Mapped[Optional["JournalEntry"]] = relationship("JournalEntry", remote_side="JournalEntry.id")

    def validate_balance(self) -> bool:
        """التحقق من توازن القيد: مجموع المدين = مجموع الدائن"""
        total_dr = sum(l.debit_amount for l in self.lines)
        total_cr = sum(l.credit_amount for l in self.lines)
        return abs(total_dr - total_cr) < Decimal("0.01")


# ── Journal Line (سطر القيد) ───────────────────────────────
class JournalLine(Base):
    """سطر واحد من سطور القيد اليومي"""
    __tablename__ = "journal_lines"
    __table_args__ = (
        CheckConstraint(
            "(debit_amount = 0 AND credit_amount > 0) OR (debit_amount > 0 AND credit_amount = 0)",
            name="chk_debit_or_credit"
        ),
        Index("ix_jl_account_date", "account_id", "tenant_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    entry_id: Mapped[str] = mapped_column(ForeignKey("journal_entries.id"), nullable=False)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # المبلغ (مدين أو دائن — واحد فقط > 0)
    debit_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    credit_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)

    # وصف السطر
    description: Mapped[Optional[str]] = mapped_column(String(500))

    # مرجع إضافي (رقم فاتورة، رقم موظف)
    reference: Mapped[Optional[str]] = mapped_column(String(200))

    # مركز التكلفة
    cost_center_id: Mapped[Optional[str]] = mapped_column(String(36))

    # الطرف (عميل / مورد / موظف)
    party_id: Mapped[Optional[str]] = mapped_column(String(36))
    party_type: Mapped[Optional[str]] = mapped_column(String(20))   # customer | supplier | employee

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relations
    entry: Mapped["JournalEntry"] = relationship(back_populates="lines")
    account: Mapped["Account"] = relationship(back_populates="journal_lines")


# ── Cost Center (مركز التكلفة) ─────────────────────────────
class CostCenter(Base):
    """
    مراكز التكلفة — مهم للمقاولات والمصانع
    يتيح توزيع المصروفات على مشاريع أو أقسام
    """
    __tablename__ = "cost_centers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(20))
    name_ar: Mapped[str] = mapped_column(String(300))
    name_en: Mapped[Optional[str]] = mapped_column(String(300))
    parent_id: Mapped[Optional[str]] = mapped_column(ForeignKey("cost_centers.id"))
    center_type: Mapped[str] = mapped_column(String(30), default="department")
    # department | project | branch | product_line
    budget: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    parent: Mapped[Optional["CostCenter"]] = relationship("CostCenter", remote_side="CostCenter.id")


# ── Fiscal Period (الفترة المالية) ─────────────────────────
class FiscalPeriod(Base):
    """الفترات المالية — شهر / ربع سنة / سنة مالية"""
    __tablename__ = "fiscal_periods"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100))          # "يناير 2026"
    period_type: Mapped[str] = mapped_column(String(20))    # month | quarter | year
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[Optional[str]] = mapped_column(String(36))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ── Account Balance Cache (رصيد سريع) ──────────────────────
class AccountBalance(Base):
    """
    Cache لأرصدة الحسابات لكل فترة مالية
    يُحدَّث بعد كل ترحيل لتسريع استخراج التقارير
    """
    __tablename__ = "account_balances"
    __table_args__ = (
        UniqueConstraint("account_id", "period_id", name="uq_account_period"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    period_id: Mapped[str] = mapped_column(ForeignKey("fiscal_periods.id"), nullable=False)

    opening_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    total_debit: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    total_credit: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    closing_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    account: Mapped["Account"] = relationship()
    period: Mapped["FiscalPeriod"] = relationship()
