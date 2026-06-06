"""
Auto-Posting Engine — محرك الترحيل التلقائي
=============================================
ده القلب الحقيقي للـ ERP.

كل عملية تجارية تنشئ قيوداً محاسبية تلقائياً:

فاتورة مبيعات    → Dr العملاء    / Cr المبيعات + Cr ض.ق.م
فاتورة مشتريات   → Dr المخزون + Dr ض.ق.م / Cr الموردون
رواتب            → Dr الرواتب    / Cr الصندوق + Cr التأمينات
حركة مخزون       → Dr ت.م.م     / Cr المخزون
دفعة عميل        → Dr البنك      / Cr العملاء
دفعة مورد        → Dr الموردون   / Cr البنك

قاعدة ذهبية: القيد المزدوج — المدين = الدائن دائماً
"""

from decimal import Decimal
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.accounting_models import (
    Account, JournalEntry, JournalLine, FiscalPeriod, AccountBalance
)
from app.accounting.engine.chart_of_accounts import SYSTEM_ACCOUNTS


# ── Entry Types ────────────────────────────────────────────
class EntryType(str, Enum):
    SALES_INVOICE    = "auto_sales_invoice"
    SALES_RETURN     = "auto_sales_return"
    PURCHASE_INVOICE = "auto_purchase_invoice"
    PURCHASE_RETURN  = "auto_purchase_return"
    CUSTOMER_PAYMENT = "auto_customer_payment"
    SUPPLIER_PAYMENT = "auto_supplier_payment"
    PAYROLL          = "auto_payroll"
    STOCK_ADJUSTMENT = "auto_stock_adjustment"
    STOCK_TRANSFER   = "auto_stock_transfer"
    COGS             = "auto_cogs"
    DEPRECIATION     = "auto_depreciation"
    MANUAL           = "manual"
    OPENING_BALANCE  = "opening_balance"
    REVERSAL         = "reversal"


@dataclass
class PostingLine:
    """سطر واحد في القيد"""
    account_code: str
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    description: str = ""
    party_id: Optional[str] = None
    party_type: Optional[str] = None
    cost_center_id: Optional[str] = None
    reference: Optional[str] = None


@dataclass
class PostingResult:
    """نتيجة عملية الترحيل"""
    success: bool
    entry_id: Optional[str] = None
    entry_number: Optional[str] = None
    message: str = ""
    lines_count: int = 0
    total_debit: Decimal = Decimal("0")


# ── Posting Engine ─────────────────────────────────────────
class PostingEngine:
    """
    محرك الترحيل — يحول أي عملية تجارية إلى قيود محاسبية
    """

    def __init__(self, db: AsyncSession, tenant_id: str):
        self.db = db
        self.tenant_id = tenant_id
        self._account_cache: Dict[str, Account] = {}

    # ── Helpers ──────────────────────────────────────────
    async def _get_account(self, code: str) -> Account:
        """جلب الحساب بالكود مع cache"""
        if code in self._account_cache:
            return self._account_cache[code]

        account = await self.db.scalar(
            select(Account).where(
                Account.tenant_id == self.tenant_id,
                Account.code == code,
                Account.is_active == True
            )
        )
        if not account:
            raise ValueError(f"الحساب {code} غير موجود في دليل الحسابات")
        if not account.is_posting:
            raise ValueError(f"الحساب {code} '{account.name_ar}' لا يقبل قيوداً مباشرة")

        self._account_cache[code] = account
        return account

    async def _next_entry_number(self) -> str:
        """توليد رقم قيد تسلسلي"""
        from sqlalchemy import func
        count = await self.db.scalar(
            select(func.count(JournalEntry.id)).where(
                JournalEntry.tenant_id == self.tenant_id
            )
        )
        year = datetime.now().year
        return f"JV-{year}-{(count or 0) + 1:06d}"

    def _validate_lines(self, lines: List[PostingLine]) -> None:
        """التحقق من توازن القيد"""
        if not lines:
            raise ValueError("القيد فارغ — يجب أن يحتوي على سطرين على الأقل")

        total_dr = sum(l.debit for l in lines)
        total_cr = sum(l.credit for l in lines)

        if abs(total_dr - total_cr) > Decimal("0.01"):
            raise ValueError(
                f"القيد غير متوازن — المدين: {total_dr} ≠ الدائن: {total_cr}\n"
                f"الفرق: {abs(total_dr - total_cr)}"
            )

        for ln in lines:
            if ln.debit < 0 or ln.credit < 0:
                raise ValueError("المبالغ يجب أن تكون موجبة")
            if ln.debit > 0 and ln.credit > 0:
                raise ValueError("السطر لا يمكن أن يكون مديناً ودائناً في نفس الوقت")
            if ln.debit == 0 and ln.credit == 0:
                raise ValueError("سطر بقيمة صفر غير مسموح به")

    async def _create_entry(
        self,
        lines: List[PostingLine],
        description: str,
        entry_type: EntryType,
        entry_date: datetime,
        source_type: Optional[str] = None,
        source_id: Optional[str] = None,
        reference: Optional[str] = None,
        created_by: Optional[str] = None,
        branch_id: Optional[str] = None,
        cost_center_id: Optional[str] = None,
        auto_post: bool = True,
    ) -> PostingResult:
        """إنشاء القيد اليومي وترحيله"""

        # 1. تحقق من التوازن
        self._validate_lines(lines)

        total_dr = sum(l.debit for l in lines)
        total_cr = sum(l.credit for l in lines)

        # 2. إنشاء رأس القيد
        entry = JournalEntry(
            tenant_id=self.tenant_id,
            branch_id=branch_id,
            cost_center_id=cost_center_id,
            entry_number=await self._next_entry_number(),
            entry_date=entry_date,
            entry_type=entry_type.value,
            source_type=source_type,
            source_id=source_id,
            reference=reference,
            description=description,
            total_debit=total_dr,
            total_credit=total_cr,
            status="draft",
            created_by=created_by,
        )
        self.db.add(entry)
        await self.db.flush()

        # 3. إنشاء سطور القيد
        for ln in lines:
            account = await self._get_account(ln.account_code)
            journal_line = JournalLine(
                entry_id=entry.id,
                account_id=account.id,
                tenant_id=self.tenant_id,
                debit_amount=ln.debit,
                credit_amount=ln.credit,
                description=ln.description or description,
                reference=ln.reference,
                party_id=ln.party_id,
                party_type=ln.party_type,
                cost_center_id=ln.cost_center_id or cost_center_id,
            )
            self.db.add(journal_line)

        # 4. ترحيل تلقائي
        if auto_post:
            entry.status = "posted"
            entry.posted_by = created_by
            entry.posted_at = datetime.now(timezone.utc)
            await self._update_balances(lines, entry_date)

        await self.db.flush()

        return PostingResult(
            success=True,
            entry_id=entry.id,
            entry_number=entry.entry_number,
            message="تم إنشاء القيد وترحيله بنجاح",
            lines_count=len(lines),
            total_debit=total_dr,
        )

    async def _update_balances(self, lines: List[PostingLine], entry_date: datetime) -> None:
        """تحديث أرصدة الحسابات بعد الترحيل"""
        period = await self._get_or_create_period(entry_date)
        for ln in lines:
            account = await self._get_account(ln.account_code)
            balance = await self.db.scalar(
                select(AccountBalance).where(
                    AccountBalance.account_id == account.id,
                    AccountBalance.period_id == period.id,
                )
            )
            if not balance:
                balance = AccountBalance(
                    tenant_id=self.tenant_id,
                    account_id=account.id,
                    period_id=period.id,
                )
                self.db.add(balance)

            balance.total_debit = (balance.total_debit or Decimal("0")) + ln.debit
            balance.total_credit = (balance.total_credit or Decimal("0")) + ln.credit

            # الرصيد الختامي حسب الرصيد الطبيعي للحساب
            if account.normal_balance == "debit":
                balance.closing_balance = (
                    (balance.opening_balance or Decimal("0"))
                    + balance.total_debit - balance.total_credit
                )
            else:
                balance.closing_balance = (
                    (balance.opening_balance or Decimal("0"))
                    + balance.total_credit - balance.total_debit
                )

    async def _get_or_create_period(self, dt: datetime) -> FiscalPeriod:
        """جلب أو إنشاء الفترة المالية"""
        from datetime import date
        month_start = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if month_start.month == 12:
            month_end = month_start.replace(year=month_start.year + 1, month=1)
        else:
            month_end = month_start.replace(month=month_start.month + 1)

        period = await self.db.scalar(
            select(FiscalPeriod).where(
                FiscalPeriod.tenant_id == self.tenant_id,
                FiscalPeriod.start_date == month_start,
                FiscalPeriod.period_type == "month",
            )
        )
        if not period:
            months_ar = ["","يناير","فبراير","مارس","أبريل","مايو","يونيو",
                         "يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
            period = FiscalPeriod(
                tenant_id=self.tenant_id,
                name=f"{months_ar[month_start.month]} {month_start.year}",
                period_type="month",
                start_date=month_start,
                end_date=month_end,
            )
            self.db.add(period)
            await self.db.flush()
        return period

    # ══════════════════════════════════════════════════════
    #  PUBLIC METHODS — Auto-Posting لكل العمليات
    # ══════════════════════════════════════════════════════

    async def post_sales_invoice(
        self,
        invoice_id: str,
        invoice_number: str,
        customer_id: str,
        subtotal: Decimal,
        tax_amount: Decimal,
        total: Decimal,
        cogs_amount: Decimal,
        entry_date: datetime,
        created_by: Optional[str] = None,
        branch_id: Optional[str] = None,
        cost_center_id: Optional[str] = None,
    ) -> PostingResult:
        """
        فاتورة المبيعات — قيدان:
        1. Dr العملاء / Cr المبيعات + Cr ض.ق.م
        2. Dr تكلفة المبيعات / Cr المخزون (COGS)
        """

        # القيد الأول: الإيراد
        revenue_lines = [
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["receivable"],
                debit=total,
                description=f"فاتورة مبيعات {invoice_number}",
                party_id=customer_id,
                party_type="customer",
                reference=invoice_number,
            ),
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["sales_revenue"],
                credit=subtotal,
                description=f"إيراد مبيعات — {invoice_number}",
                cost_center_id=cost_center_id,
            ),
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["vat_payable"],
                credit=tax_amount,
                description=f"ض.ق.م محصلة — {invoice_number}",
                reference=invoice_number,
            ),
        ]

        result = await self._create_entry(
            lines=revenue_lines,
            description=f"فاتورة مبيعات رقم {invoice_number}",
            entry_type=EntryType.SALES_INVOICE,
            entry_date=entry_date,
            source_type="Invoice",
            source_id=invoice_id,
            reference=invoice_number,
            created_by=created_by,
            branch_id=branch_id,
        )

        # القيد الثاني: تكلفة المبيعات (إذا وُجد مخزون)
        if cogs_amount > 0:
            cogs_lines = [
                PostingLine(
                    account_code=SYSTEM_ACCOUNTS["cogs"],
                    debit=cogs_amount,
                    description=f"تكلفة مبيعات — {invoice_number}",
                    cost_center_id=cost_center_id,
                ),
                PostingLine(
                    account_code=SYSTEM_ACCOUNTS["inventory"],
                    credit=cogs_amount,
                    description=f"خروج بضاعة — {invoice_number}",
                ),
            ]
            await self._create_entry(
                lines=cogs_lines,
                description=f"تكلفة مبيعات — {invoice_number}",
                entry_type=EntryType.COGS,
                entry_date=entry_date,
                source_type="Invoice",
                source_id=invoice_id,
                created_by=created_by,
                branch_id=branch_id,
            )

        return result

    async def post_purchase_invoice(
        self,
        po_id: str,
        po_number: str,
        supplier_id: str,
        subtotal: Decimal,
        tax_amount: Decimal,
        total: Decimal,
        entry_date: datetime,
        created_by: Optional[str] = None,
        branch_id: Optional[str] = None,
    ) -> PostingResult:
        """
        فاتورة المشتريات:
        Dr المخزون + Dr ض.ق.م / Cr الموردون
        """
        lines = [
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["inventory"],
                debit=subtotal,
                description=f"استلام بضاعة — أمر شراء {po_number}",
            ),
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["vat_receivable"],
                debit=tax_amount,
                description=f"ض.ق.م مسترد — {po_number}",
            ),
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["payable"],
                credit=total,
                description=f"مستحق للمورد — {po_number}",
                party_id=supplier_id,
                party_type="supplier",
                reference=po_number,
            ),
        ]

        return await self._create_entry(
            lines=lines,
            description=f"فاتورة مشتريات — {po_number}",
            entry_type=EntryType.PURCHASE_INVOICE,
            entry_date=entry_date,
            source_type="PurchaseOrder",
            source_id=po_id,
            reference=po_number,
            created_by=created_by,
            branch_id=branch_id,
        )

    async def post_customer_payment(
        self,
        invoice_id: str,
        invoice_number: str,
        customer_id: str,
        amount: Decimal,
        payment_method: str,  # cash | bank
        entry_date: datetime,
        created_by: Optional[str] = None,
        branch_id: Optional[str] = None,
    ) -> PostingResult:
        """
        دفعة من عميل:
        Dr الصندوق/البنك / Cr العملاء
        """
        debit_account = SYSTEM_ACCOUNTS["bank"] if payment_method == "bank" else SYSTEM_ACCOUNTS["cash"]
        lines = [
            PostingLine(
                account_code=debit_account,
                debit=amount,
                description=f"تحصيل من العميل — {invoice_number}",
                reference=invoice_number,
            ),
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["receivable"],
                credit=amount,
                description=f"سداد فاتورة {invoice_number}",
                party_id=customer_id,
                party_type="customer",
                reference=invoice_number,
            ),
        ]

        return await self._create_entry(
            lines=lines,
            description=f"تحصيل فاتورة {invoice_number}",
            entry_type=EntryType.CUSTOMER_PAYMENT,
            entry_date=entry_date,
            source_type="Invoice",
            source_id=invoice_id,
            created_by=created_by,
            branch_id=branch_id,
        )

    async def post_supplier_payment(
        self,
        po_id: str,
        po_number: str,
        supplier_id: str,
        amount: Decimal,
        payment_method: str,
        withholding_tax: Decimal,
        entry_date: datetime,
        created_by: Optional[str] = None,
        branch_id: Optional[str] = None,
    ) -> PostingResult:
        """
        دفعة لمورد:
        Dr الموردون / Cr البنك + Cr خصم وإضافة (إن وجد)
        """
        lines = [
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["payable"],
                debit=amount,
                description=f"سداد للمورد — {po_number}",
                party_id=supplier_id,
                party_type="supplier",
                reference=po_number,
            ),
        ]

        net_payment = amount - withholding_tax
        bank_account = SYSTEM_ACCOUNTS["bank"] if payment_method == "bank" else SYSTEM_ACCOUNTS["cash"]

        lines.append(PostingLine(
            account_code=bank_account,
            credit=net_payment,
            description=f"صرف للمورد — {po_number}",
            reference=po_number,
        ))

        if withholding_tax > 0:
            lines.append(PostingLine(
                account_code=SYSTEM_ACCOUNTS["withholding_tax"],
                credit=withholding_tax,
                description=f"خصم وإضافة — {po_number} ({float(withholding_tax):.2f})",
                reference=po_number,
            ))

        return await self._create_entry(
            lines=lines,
            description=f"دفعة للمورد — {po_number}",
            entry_type=EntryType.SUPPLIER_PAYMENT,
            entry_date=entry_date,
            source_type="PurchaseOrder",
            source_id=po_id,
            created_by=created_by,
            branch_id=branch_id,
        )

    async def post_payroll(
        self,
        period_name: str,
        total_gross: Decimal,
        total_social_insurance_employee: Decimal,
        total_social_insurance_employer: Decimal,
        total_income_tax: Decimal,
        total_net: Decimal,
        entry_date: datetime,
        created_by: Optional[str] = None,
        branch_id: Optional[str] = None,
        cost_center_id: Optional[str] = None,
    ) -> PostingResult:
        """
        قيد الرواتب الشهري:
        Dr الرواتب والأجور (إجمالي)
        Dr تأمينات اجتماعية (حصة صاحب العمل)
          Cr رواتب مستحقة (صافي)
          Cr تأمينات اجتماعية مستحقة (حصة موظف + حصة صاحب عمل)
          Cr ضريبة دخل مستحقة
        """
        total_social = total_social_insurance_employee + total_social_insurance_employer

        lines = [
            # مدين
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["salaries_expense"],
                debit=total_gross,
                description=f"رواتب شهر {period_name}",
                cost_center_id=cost_center_id,
            ),
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["social_insurance_exp"],
                debit=total_social_insurance_employer,
                description=f"تأمينات — حصة صاحب العمل {period_name}",
                cost_center_id=cost_center_id,
            ),
            # دائن
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["accrued_salaries"],
                credit=total_net,
                description=f"رواتب مستحقة (صافي) {period_name}",
            ),
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["social_insurance_liab"],
                credit=total_social,
                description=f"تأمينات اجتماعية مستحقة {period_name}",
            ),
            PostingLine(
                account_code="2121",  # ضريبة الدخل المستحقة
                credit=total_income_tax,
                description=f"ضريبة دخل موظفين {period_name}",
            ),
        ]

        return await self._create_entry(
            lines=lines,
            description=f"قيد رواتب {period_name}",
            entry_type=EntryType.PAYROLL,
            entry_date=entry_date,
            created_by=created_by,
            branch_id=branch_id,
            cost_center_id=cost_center_id,
        )

    async def post_payroll_payment(
        self,
        period_name: str,
        total_net: Decimal,
        payment_method: str,
        entry_date: datetime,
        created_by: Optional[str] = None,
    ) -> PostingResult:
        """صرف الرواتب: Dr رواتب مستحقة / Cr الصندوق أو البنك"""
        payment_account = SYSTEM_ACCOUNTS["bank"] if payment_method == "bank" else SYSTEM_ACCOUNTS["cash"]
        lines = [
            PostingLine(
                account_code=SYSTEM_ACCOUNTS["accrued_salaries"],
                debit=total_net,
                description=f"صرف رواتب {period_name}",
            ),
            PostingLine(
                account_code=payment_account,
                credit=total_net,
                description=f"صرف رواتب {period_name}",
            ),
        ]
        return await self._create_entry(
            lines=lines,
            description=f"صرف رواتب {period_name}",
            entry_type=EntryType.PAYROLL,
            entry_date=entry_date,
            created_by=created_by,
        )

    async def post_stock_adjustment(
        self,
        product_name: str,
        quantity: Decimal,
        unit_cost: Decimal,
        adjustment_type: str,   # "in" | "out" | "damage" | "correction"
        entry_date: datetime,
        created_by: Optional[str] = None,
        cost_center_id: Optional[str] = None,
    ) -> PostingResult:
        """
        تسوية المخزون:
        زيادة:  Dr المخزون / Cr إيرادات متنوعة
        نقص:    Dr مصروفات خسائر مخزون / Cr المخزون
        تالف:   Dr مصروفات / Cr المخزون
        """
        amount = abs(quantity * unit_cost)
        if amount == 0:
            return PostingResult(success=True, message="مبلغ صفر — لم يُنشأ قيد")

        if adjustment_type == "in":
            lines = [
                PostingLine(account_code=SYSTEM_ACCOUNTS["inventory"], debit=amount,
                            description=f"تسوية مخزون — {product_name}"),
                PostingLine(account_code="4220", credit=amount,
                            description=f"زيادة مخزون — {product_name}"),
            ]
        else:  # out / damage / correction
            lines = [
                PostingLine(account_code="5190", debit=amount,
                            description=f"نقص/تلف مخزون — {product_name}",
                            cost_center_id=cost_center_id),
                PostingLine(account_code=SYSTEM_ACCOUNTS["inventory"], credit=amount,
                            description=f"خروج مخزون — {product_name}"),
            ]

        return await self._create_entry(
            lines=lines,
            description=f"تسوية مخزون — {product_name}",
            entry_type=EntryType.STOCK_ADJUSTMENT,
            entry_date=entry_date,
            created_by=created_by,
        )

    async def post_depreciation(
        self,
        asset_name: str,
        asset_type: str,  # building | machinery | vehicle | it
        amount: Decimal,
        entry_date: datetime,
        created_by: Optional[str] = None,
    ) -> PostingResult:
        """
        قيد الاهتلاك الشهري:
        Dr مصروف اهتلاك / Cr مجمع الاهتلاك
        """
        expense_map = {
            "building":  ("5210", "1221"),
            "machinery": ("5220", "1231"),
            "vehicle":   ("5230", "1241"),
            "it":        ("5240", "1251"),
        }
        expense_code, accum_code = expense_map.get(asset_type, ("5220", "1231"))

        lines = [
            PostingLine(account_code=expense_code, debit=amount,
                        description=f"اهتلاك {asset_name}"),
            PostingLine(account_code=accum_code, credit=amount,
                        description=f"مجمع اهتلاك {asset_name}"),
        ]
        return await self._create_entry(
            lines=lines,
            description=f"اهتلاك شهري — {asset_name}",
            entry_type=EntryType.DEPRECIATION,
            entry_date=entry_date,
            created_by=created_by,
        )

    async def post_manual_entry(
        self,
        lines: List[PostingLine],
        description: str,
        entry_date: datetime,
        reference: Optional[str] = None,
        created_by: Optional[str] = None,
        auto_post: bool = False,   # القيود اليدوية تحتاج مراجعة قبل الترحيل
    ) -> PostingResult:
        """قيد يدوي — يُدخله المحاسب مباشرة"""
        return await self._create_entry(
            lines=lines,
            description=description,
            entry_type=EntryType.MANUAL,
            entry_date=entry_date,
            reference=reference,
            created_by=created_by,
            auto_post=auto_post,
        )

    async def reverse_entry(
        self,
        entry_id: str,
        reversal_date: datetime,
        reason: str,
        created_by: Optional[str] = None,
    ) -> PostingResult:
        """
        عكس قيد موجود — Reversing Entry
        يُنشئ قيداً عكسياً يلغي أثر القيد الأصلي
        """
        original = await self.db.get(JournalEntry, entry_id)
        if not original:
            raise ValueError("القيد غير موجود")
        if original.tenant_id != self.tenant_id:
            raise ValueError("القيد لا ينتمي لهذه الشركة")
        if original.status != "posted":
            raise ValueError("يمكن عكس القيود المرحّلة فقط")
        if original.is_reversal:
            raise ValueError("لا يمكن عكس قيد عكسي")

        # قراءة سطور القيد الأصلي وعكسها
        original_lines_result = await self.db.scalars(
            select(JournalLine).where(JournalLine.entry_id == entry_id)
        )
        original_lines = original_lines_result.all()

        reversal_lines = [
            PostingLine(
                account_code=(await self._get_account_code_by_id(ln.account_id)),
                debit=ln.credit_amount,
                credit=ln.debit_amount,
                description=f"عكس: {ln.description}",
                party_id=ln.party_id,
                party_type=ln.party_type,
                cost_center_id=ln.cost_center_id,
                reference=original.entry_number,
            )
            for ln in original_lines
        ]

        result = await self._create_entry(
            lines=reversal_lines,
            description=f"عكس قيد {original.entry_number} — {reason}",
            entry_type=EntryType.REVERSAL,
            entry_date=reversal_date,
            source_type="JournalEntry",
            source_id=entry_id,
            reference=original.entry_number,
            created_by=created_by,
        )

        # تحديث القيد الأصلي
        original.status = "reversed"
        await self.db.flush()

        return result

    async def _get_account_code_by_id(self, account_id: str) -> str:
        """جلب كود الحساب من الـ ID"""
        account = await self.db.get(Account, account_id)
        if not account:
            raise ValueError(f"الحساب {account_id} غير موجود")
        self._account_cache[account.code] = account
        return account.code
