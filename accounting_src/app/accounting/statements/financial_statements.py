"""
Financial Statements Engine — محرك القوائم المالية
====================================================
- ميزان المراجعة     (Trial Balance)
- قائمة الدخل       (Profit & Loss)
- المركز المالي     (Balance Sheet)
- التدفق النقدي     (Cash Flow — Indirect Method)
- أعمار الديون      (Aging Report)
- كشف حساب          (Account Statement / Ledger)
"""

from decimal import Decimal
from datetime import datetime, date
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload

from app.models.accounting_models import (
    Account, JournalEntry, JournalLine, AccountBalance,
    FiscalPeriod, AccountType
)


@dataclass
class TrialBalanceLine:
    code: str
    name: str
    account_type: str
    opening_debit: Decimal = Decimal("0")
    opening_credit: Decimal = Decimal("0")
    period_debit: Decimal = Decimal("0")
    period_credit: Decimal = Decimal("0")
    closing_debit: Decimal = Decimal("0")
    closing_credit: Decimal = Decimal("0")


@dataclass
class PLStatement:
    period_name: str
    from_date: date
    to_date: date
    # الإيرادات
    gross_revenue: Decimal = Decimal("0")
    sales_returns: Decimal = Decimal("0")
    sales_discounts: Decimal = Decimal("0")
    net_revenue: Decimal = Decimal("0")
    # التكاليف
    cogs: Decimal = Decimal("0")
    gross_profit: Decimal = Decimal("0")
    gross_profit_pct: Decimal = Decimal("0")
    # مصروفات
    operating_expenses: Decimal = Decimal("0")
    salary_expenses: Decimal = Decimal("0")
    depreciation: Decimal = Decimal("0")
    financial_expenses: Decimal = Decimal("0")
    other_expenses: Decimal = Decimal("0")
    total_expenses: Decimal = Decimal("0")
    # أرباح
    operating_profit: Decimal = Decimal("0")
    other_revenue: Decimal = Decimal("0")
    profit_before_tax: Decimal = Decimal("0")
    income_tax: Decimal = Decimal("0")
    net_profit: Decimal = Decimal("0")
    net_profit_pct: Decimal = Decimal("0")
    # تفاصيل
    revenue_breakdown: List[Dict] = field(default_factory=list)
    expense_breakdown: List[Dict] = field(default_factory=list)


@dataclass
class BalanceSheet:
    as_of_date: date
    # الأصول
    current_assets: Dict[str, Decimal] = field(default_factory=dict)
    fixed_assets: Dict[str, Decimal] = field(default_factory=dict)
    total_current_assets: Decimal = Decimal("0")
    total_fixed_assets: Decimal = Decimal("0")
    total_assets: Decimal = Decimal("0")
    # الخصوم
    current_liabilities: Dict[str, Decimal] = field(default_factory=dict)
    long_term_liabilities: Dict[str, Decimal] = field(default_factory=dict)
    total_current_liab: Decimal = Decimal("0")
    total_long_term_liab: Decimal = Decimal("0")
    total_liabilities: Decimal = Decimal("0")
    # حقوق الملكية
    equity: Dict[str, Decimal] = field(default_factory=dict)
    total_equity: Decimal = Decimal("0")
    total_liab_equity: Decimal = Decimal("0")
    # التحقق
    is_balanced: bool = False


@dataclass
class AgingBucket:
    label: str
    days_from: int
    days_to: int
    amount: Decimal = Decimal("0")
    count: int = 0


# ── Financial Statements Engine ────────────────────────────
class FinancialStatementsEngine:

    def __init__(self, db: AsyncSession, tenant_id: str):
        self.db = db
        self.tenant_id = tenant_id

    # ── Helper: حساب رصيد حساب في فترة ───────────────────
    async def _get_account_balance(
        self, account_code: str,
        from_date: datetime, to_date: datetime
    ) -> Dict[str, Decimal]:
        """جلب مجموع المدين والدائن لحساب في فترة معينة"""
        result = await self.db.execute(
            select(
                func.coalesce(func.sum(JournalLine.debit_amount), 0).label("total_debit"),
                func.coalesce(func.sum(JournalLine.credit_amount), 0).label("total_credit"),
            )
            .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
            .join(Account, JournalLine.account_id == Account.id)
            .where(
                JournalLine.tenant_id == self.tenant_id,
                Account.code == account_code,
                JournalEntry.status == "posted",
                JournalEntry.entry_date >= from_date,
                JournalEntry.entry_date <= to_date,
            )
        )
        row = result.first()
        dr = Decimal(str(row.total_debit)) if row else Decimal("0")
        cr = Decimal(str(row.total_credit)) if row else Decimal("0")
        return {"debit": dr, "credit": cr, "net": dr - cr}

    async def _get_type_balance(
        self, account_type: str,
        from_date: datetime, to_date: datetime,
        parent_code_prefix: Optional[str] = None,
    ) -> Decimal:
        """مجموع صافي حسابات نوع معين في فترة"""
        query = (
            select(
                func.coalesce(func.sum(JournalLine.debit_amount), 0).label("dr"),
                func.coalesce(func.sum(JournalLine.credit_amount), 0).label("cr"),
            )
            .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
            .join(Account, JournalLine.account_id == Account.id)
            .where(
                JournalLine.tenant_id == self.tenant_id,
                Account.account_type == account_type,
                Account.is_posting == True,
                JournalEntry.status == "posted",
                JournalEntry.entry_date >= from_date,
                JournalEntry.entry_date <= to_date,
            )
        )
        if parent_code_prefix:
            query = query.where(Account.code.like(f"{parent_code_prefix}%"))

        result = await self.db.execute(query)
        row = result.first()
        dr = Decimal(str(row.dr)) if row else Decimal("0")
        cr = Decimal(str(row.cr)) if row else Decimal("0")
        return dr - cr

    async def _get_account_details(
        self, code_prefix: str,
        from_date: datetime, to_date: datetime,
    ) -> List[Dict]:
        """تفاصيل حسابات بكود يبدأ بـ prefix"""
        accounts_result = await self.db.scalars(
            select(Account).where(
                Account.tenant_id == self.tenant_id,
                Account.code.like(f"{code_prefix}%"),
                Account.is_posting == True,
                Account.is_active == True,
            ).order_by(Account.code)
        )
        accounts = accounts_result.all()

        details = []
        for acc in accounts:
            bal = await self._get_account_balance(acc.code, from_date, to_date)
            if bal["debit"] != 0 or bal["credit"] != 0:
                details.append({
                    "code": acc.code,
                    "name": acc.name_ar,
                    "debit": float(bal["debit"]),
                    "credit": float(bal["credit"]),
                    "net": float(bal["net"]),
                })
        return details

    # ══════════════════════════════════════════════════════
    #  1. ميزان المراجعة — Trial Balance
    # ══════════════════════════════════════════════════════
    async def trial_balance(
        self,
        from_date: datetime,
        to_date: datetime,
    ) -> Dict[str, Any]:

        accounts_result = await self.db.scalars(
            select(Account).where(
                Account.tenant_id == self.tenant_id,
                Account.is_posting == True,
                Account.is_active == True,
            ).order_by(Account.code)
        )
        accounts = accounts_result.all()

        lines = []
        total_dr = Decimal("0")
        total_cr = Decimal("0")

        for acc in accounts:
            bal = await self._get_account_balance(acc.code, from_date, to_date)
            if bal["debit"] == 0 and bal["credit"] == 0:
                continue

            line = {
                "code": acc.code,
                "name": acc.name_ar,
                "type": acc.account_type,
                "debit": float(bal["debit"]),
                "credit": float(bal["credit"]),
                "balance": float(abs(bal["net"])),
                "balance_side": "debit" if bal["net"] >= 0 else "credit",
            }

            # الرصيد الطبيعي
            if acc.normal_balance == "debit":
                if bal["net"] >= 0:
                    line["closing_debit"] = float(abs(bal["net"]))
                    line["closing_credit"] = 0
                    total_dr += abs(bal["net"])
                else:
                    line["closing_debit"] = 0
                    line["closing_credit"] = float(abs(bal["net"]))
                    total_cr += abs(bal["net"])
            else:
                if bal["net"] <= 0:
                    line["closing_credit"] = float(abs(bal["net"]))
                    line["closing_debit"] = 0
                    total_cr += abs(bal["net"])
                else:
                    line["closing_credit"] = 0
                    line["closing_debit"] = float(abs(bal["net"]))
                    total_dr += abs(bal["net"])

            lines.append(line)

        return {
            "from_date": str(from_date.date()),
            "to_date": str(to_date.date()),
            "lines": lines,
            "totals": {
                "total_debit": float(total_dr),
                "total_credit": float(total_cr),
                "is_balanced": abs(total_dr - total_cr) < Decimal("0.01"),
                "difference": float(abs(total_dr - total_cr)),
            },
            "lines_count": len(lines),
        }

    # ══════════════════════════════════════════════════════
    #  2. قائمة الدخل — P&L
    # ══════════════════════════════════════════════════════
    async def profit_and_loss(
        self,
        from_date: datetime,
        to_date: datetime,
    ) -> Dict[str, Any]:

        async def _sum(prefix: str) -> Decimal:
            return await self._get_type_balance("revenue", from_date, to_date, prefix) or \
                   await self._get_type_balance("expense", from_date, to_date, prefix) or \
                   await self._get_type_balance("cogs", from_date, to_date, prefix)

        # ── الإيرادات ────────────────────────────────────
        gross_revenue = abs(await self._get_type_balance(AccountType.REVENUE, from_date, to_date, "4110"))
        service_revenue = abs(await self._get_type_balance(AccountType.REVENUE, from_date, to_date, "4120"))
        sales_returns = abs(await self._get_type_balance(AccountType.REVENUE, from_date, to_date, "4130"))
        sales_discount = abs(await self._get_type_balance(AccountType.REVENUE, from_date, to_date, "4140"))
        other_revenue = abs(await self._get_type_balance(AccountType.REVENUE, from_date, to_date, "4200"))

        total_revenue = gross_revenue + service_revenue
        net_revenue = total_revenue - sales_returns - sales_discount

        # ── تكلفة المبيعات ───────────────────────────────
        cogs = await self._get_type_balance(AccountType.COGS, from_date, to_date)

        gross_profit = net_revenue - cogs
        gross_margin = (gross_profit / net_revenue * 100) if net_revenue > 0 else Decimal("0")

        # ── المصروفات ────────────────────────────────────
        salaries = await self._get_type_balance(AccountType.EXPENSE, from_date, to_date, "511")
        rent_util = await self._get_type_balance(AccountType.EXPENSE, from_date, to_date, "512")
        maintenance = await self._get_type_balance(AccountType.EXPENSE, from_date, to_date, "514")
        marketing = await self._get_type_balance(AccountType.EXPENSE, from_date, to_date, "515")
        depreciation = await self._get_type_balance(AccountType.EXPENSE, from_date, to_date, "52")
        financial_exp = await self._get_type_balance(AccountType.EXPENSE, from_date, to_date, "53")
        income_tax = await self._get_type_balance(AccountType.EXPENSE, from_date, to_date, "54")
        other_exp = await self._get_type_balance(AccountType.EXPENSE, from_date, to_date, "516")

        operating_exp = salaries + rent_util + maintenance + marketing + depreciation
        total_expenses = operating_exp + financial_exp + other_exp

        operating_profit = gross_profit - operating_exp
        profit_before_tax = operating_profit + other_revenue - financial_exp
        net_profit = profit_before_tax - income_tax
        net_margin = (net_profit / net_revenue * 100) if net_revenue > 0 else Decimal("0")

        # ── التفاصيل ─────────────────────────────────────
        revenue_details = await self._get_account_details("41", from_date, to_date)
        expense_details = await self._get_account_details("51", from_date, to_date)

        return {
            "period": {
                "from": str(from_date.date()),
                "to": str(to_date.date()),
            },
            "revenue": {
                "product_sales": float(gross_revenue),
                "service_sales": float(service_revenue),
                "total_sales": float(total_revenue),
                "less_returns": float(sales_returns),
                "less_discounts": float(sales_discount),
                "net_revenue": float(net_revenue),
                "other_revenue": float(other_revenue),
            },
            "cost_of_sales": {
                "cogs": float(cogs),
            },
            "gross_profit": float(gross_profit),
            "gross_margin_pct": float(gross_margin.quantize(Decimal("0.01"))),
            "operating_expenses": {
                "salaries_wages": float(salaries),
                "rent_utilities": float(rent_util),
                "maintenance": float(maintenance),
                "marketing": float(marketing),
                "depreciation": float(depreciation),
                "other": float(other_exp),
                "total": float(operating_exp),
            },
            "operating_profit": float(operating_profit),
            "financial_expenses": float(financial_exp),
            "profit_before_tax": float(profit_before_tax),
            "income_tax": float(income_tax),
            "net_profit": float(net_profit),
            "net_margin_pct": float(net_margin.quantize(Decimal("0.01"))),
            "summary": {
                "is_profitable": net_profit > 0,
                "ebitda": float(operating_profit + depreciation),
            },
            "details": {
                "revenue": revenue_details,
                "expenses": expense_details,
            },
        }

    # ══════════════════════════════════════════════════════
    #  3. المركز المالي — Balance Sheet
    # ══════════════════════════════════════════════════════
    async def balance_sheet(self, as_of_date: datetime) -> Dict[str, Any]:
        # نبدأ من أول السنة المالية
        year_start = as_of_date.replace(month=1, day=1, hour=0, minute=0, second=0)
        # الفترة الكاملة من البداية
        full_start = datetime(2000, 1, 1, tzinfo=as_of_date.tzinfo)

        async def _acc_bal(code_prefix: str) -> Decimal:
            """رصيد تراكمي من البداية حتى تاريخ القوائم"""
            result = await self.db.execute(
                select(
                    func.coalesce(func.sum(JournalLine.debit_amount), 0).label("dr"),
                    func.coalesce(func.sum(JournalLine.credit_amount), 0).label("cr"),
                )
                .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
                .join(Account, JournalLine.account_id == Account.id)
                .where(
                    JournalLine.tenant_id == self.tenant_id,
                    Account.code.like(f"{code_prefix}%"),
                    Account.is_posting == True,
                    JournalEntry.status == "posted",
                    JournalEntry.entry_date <= as_of_date,
                )
            )
            row = result.first()
            dr = Decimal(str(row.dr)) if row else Decimal("0")
            cr = Decimal(str(row.cr)) if row else Decimal("0")
            return dr - cr

        # ── الأصول المتداولة ──────────────────────────────
        cash          = await _acc_bal("1110")
        bank          = await _acc_bal("1120") + await _acc_bal("1121")
        receivable    = await _acc_bal("1130") + await _acc_bal("1131")
        inventory     = await _acc_bal("1140") + await _acc_bal("1141") + await _acc_bal("1142") + await _acc_bal("1143")
        prepaid       = await _acc_bal("1150")
        vat_rec       = await _acc_bal("1160")
        emp_advances  = await _acc_bal("1170")
        other_rec     = await _acc_bal("1180")

        current_assets = {
            "الصندوق": cash, "البنك": bank,
            "ذمم مدينة (عملاء)": receivable,
            "المخزون": inventory,
            "مصروفات مقدمة": prepaid,
            "ض.ق.م مستردة": vat_rec,
            "سلف الموظفين": emp_advances,
            "مدينون متنوعون": other_rec,
        }
        total_current = sum(v for v in current_assets.values() if v > 0)

        # ── الأصول الثابتة ────────────────────────────────
        land          = await _acc_bal("1210")
        buildings     = await _acc_bal("1220") + await _acc_bal("1221")  # صافي
        machinery     = await _acc_bal("1230") + await _acc_bal("1231")
        vehicles      = await _acc_bal("1240") + await _acc_bal("1241")
        it_equip      = await _acc_bal("1250") + await _acc_bal("1251")
        intangible    = await _acc_bal("1260")

        fixed_assets = {
            "أراضي": land, "مباني (صافي)": buildings,
            "آلات ومعدات (صافي)": machinery,
            "سيارات (صافي)": vehicles,
            "أجهزة (صافي)": it_equip,
            "أصول غير ملموسة": intangible,
        }
        total_fixed = sum(v for v in fixed_assets.values() if v > 0)
        total_assets = total_current + total_fixed

        # ── الخصوم المتداولة ──────────────────────────────
        payable       = abs(await _acc_bal("2110") + await _acc_bal("2111"))
        vat_pay       = abs(await _acc_bal("2120"))
        income_tax_p  = abs(await _acc_bal("2121"))
        withholding   = abs(await _acc_bal("2122"))
        accrued_sal   = abs(await _acc_bal("2130"))
        social_ins    = abs(await _acc_bal("2131"))
        other_pay     = abs(await _acc_bal("2140"))
        deferred_rev  = abs(await _acc_bal("2150"))
        short_loans   = abs(await _acc_bal("2160"))

        current_liab = {
            "ذمم دائنة (موردون)": payable,
            "ض.ق.م محصلة": vat_pay,
            "ضريبة دخل مستحقة": income_tax_p,
            "خصم وإضافة": withholding,
            "رواتب مستحقة": accrued_sal,
            "تأمينات اجتماعية": social_ins,
            "دائنون متنوعون": other_pay,
            "إيرادات مقدمة": deferred_rev,
            "قروض قصيرة": short_loans,
        }
        total_current_liab = sum(v for v in current_liab.values() if v > 0)

        long_loans    = abs(await _acc_bal("2210"))
        finance_lease = abs(await _acc_bal("2220"))
        long_liab = {"قروض بنكية طويلة": long_loans, "إيجار تمويلي": finance_lease}
        total_long_liab = sum(v for v in long_liab.values() if v > 0)
        total_liab = total_current_liab + total_long_liab

        # ── حقوق الملكية ──────────────────────────────────
        capital       = abs(await _acc_bal("3100"))
        reserves      = abs(await _acc_bal("3200"))
        retained_earn = abs(await _acc_bal("3300"))
        # صافي الربح من قائمة الدخل
        revenue_total = abs(await _acc_bal("4"))
        expense_total = await _acc_bal("5") + await _acc_bal("6")
        current_year_profit = revenue_total - expense_total

        equity_items = {
            "رأس المال": capital,
            "الاحتياطيات": reserves,
            "الأرباح المرحلة": retained_earn,
            "صافي ربح السنة الحالية": current_year_profit,
        }
        total_equity = sum(equity_items.values())
        total_liab_equity = total_liab + total_equity

        return {
            "as_of_date": str(as_of_date.date()),
            "assets": {
                "current_assets": {k: float(v) for k, v in current_assets.items() if v != 0},
                "fixed_assets": {k: float(v) for k, v in fixed_assets.items() if v != 0},
                "total_current_assets": float(total_current),
                "total_fixed_assets": float(total_fixed),
                "total_assets": float(total_assets),
            },
            "liabilities": {
                "current_liabilities": {k: float(v) for k, v in current_liab.items() if v != 0},
                "long_term_liabilities": {k: float(v) for k, v in long_liab.items() if v != 0},
                "total_current_liabilities": float(total_current_liab),
                "total_long_term_liabilities": float(total_long_liab),
                "total_liabilities": float(total_liab),
            },
            "equity": {
                "items": {k: float(v) for k, v in equity_items.items()},
                "total_equity": float(total_equity),
            },
            "total_liabilities_and_equity": float(total_liab_equity),
            "is_balanced": abs(total_assets - total_liab_equity) < Decimal("0.01"),
            "difference": float(abs(total_assets - total_liab_equity)),
        }

    # ══════════════════════════════════════════════════════
    #  4. كشف حساب — Account Ledger
    # ══════════════════════════════════════════════════════
    async def account_ledger(
        self,
        account_code: str,
        from_date: datetime,
        to_date: datetime,
        party_id: Optional[str] = None,
    ) -> Dict[str, Any]:

        account = await self.db.scalar(
            select(Account).where(
                Account.tenant_id == self.tenant_id,
                Account.code == account_code,
            )
        )
        if not account:
            raise ValueError(f"الحساب {account_code} غير موجود")

        # قيود الفترة
        query = (
            select(JournalLine, JournalEntry)
            .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
            .where(
                JournalLine.tenant_id == self.tenant_id,
                JournalLine.account_id == account.id,
                JournalEntry.status == "posted",
                JournalEntry.entry_date >= from_date,
                JournalEntry.entry_date <= to_date,
            )
            .order_by(JournalEntry.entry_date, JournalEntry.entry_number)
        )
        if party_id:
            query = query.where(JournalLine.party_id == party_id)

        result = await self.db.execute(query)
        rows = result.all()

        running_balance = Decimal("0")
        transactions = []

        for line, entry in rows:
            if account.normal_balance == "debit":
                running_balance += line.debit_amount - line.credit_amount
            else:
                running_balance += line.credit_amount - line.debit_amount

            transactions.append({
                "date": str(entry.entry_date.date()),
                "entry_number": entry.entry_number,
                "entry_type": entry.entry_type,
                "description": line.description or entry.description,
                "reference": line.reference,
                "debit": float(line.debit_amount),
                "credit": float(line.credit_amount),
                "balance": float(running_balance),
                "party_id": line.party_id,
            })

        total_dr = sum(Decimal(str(t["debit"])) for t in transactions)
        total_cr = sum(Decimal(str(t["credit"])) for t in transactions)

        return {
            "account": {"code": account.code, "name": account.name_ar, "type": account.account_type},
            "period": {"from": str(from_date.date()), "to": str(to_date.date())},
            "transactions": transactions,
            "totals": {
                "total_debit": float(total_dr),
                "total_credit": float(total_cr),
                "closing_balance": float(running_balance),
                "balance_side": "مدين" if running_balance >= 0 else "دائن",
            },
        }

    # ══════════════════════════════════════════════════════
    #  5. أعمار الديون — Aging Report
    # ══════════════════════════════════════════════════════
    async def aging_report(
        self,
        party_type: str,  # "customer" | "supplier"
        as_of_date: datetime,
    ) -> Dict[str, Any]:
        from app.models.all_models import Invoice, Party
        from datetime import timedelta

        buckets = [
            {"label": "جاري (0-30 يوم)", "from": 0, "to": 30},
            {"label": "31-60 يوم", "from": 31, "to": 60},
            {"label": "61-90 يوم", "from": 61, "to": 90},
            {"label": "أكثر من 90 يوم", "from": 91, "to": 99999},
        ]

        inv_type = "sale" if party_type == "customer" else "purchase"
        overdue_invoices = await self.db.scalars(
            select(Invoice).where(
                Invoice.tenant_id == self.tenant_id,
                Invoice.invoice_type == inv_type,
                Invoice.status.in_(["issued", "partial"]),
                Invoice.due_date.isnot(None),
            )
        )
        invoices = overdue_invoices.all()

        result_buckets = {b["label"]: {"amount": Decimal("0"), "count": 0} for b in buckets}
        party_summary: Dict[str, Dict] = {}

        for inv in invoices:
            outstanding = inv.total - inv.paid_amount
            if outstanding <= 0:
                continue

            days_overdue = (as_of_date.date() - inv.due_date).days
            days_overdue = max(0, days_overdue)

            # Bucket
            for b in buckets:
                if b["from"] <= days_overdue <= b["to"]:
                    result_buckets[b["label"]]["amount"] += outstanding
                    result_buckets[b["label"]]["count"] += 1
                    break

            # Party summary
            pid = str(inv.party_id)
            if pid not in party_summary:
                party = await self.db.get(Party, pid)
                party_summary[pid] = {
                    "party_id": pid,
                    "party_name": party.name if party else "غير معروف",
                    "total_outstanding": Decimal("0"),
                    "oldest_invoice_days": 0,
                    "invoices_count": 0,
                }
            party_summary[pid]["total_outstanding"] += outstanding
            party_summary[pid]["invoices_count"] += 1
            party_summary[pid]["oldest_invoice_days"] = max(
                party_summary[pid]["oldest_invoice_days"], days_overdue
            )

        total_outstanding = sum(b["amount"] for b in result_buckets.values())
        top_debtors = sorted(
            party_summary.values(),
            key=lambda x: x["total_outstanding"],
            reverse=True
        )[:10]

        return {
            "as_of_date": str(as_of_date.date()),
            "party_type": party_type,
            "buckets": [
                {
                    "label": label,
                    "amount": float(data["amount"]),
                    "count": data["count"],
                    "pct": float(data["amount"] / total_outstanding * 100) if total_outstanding > 0 else 0,
                }
                for label, data in result_buckets.items()
            ],
            "total_outstanding": float(total_outstanding),
            "top_debtors": [
                {**p, "total_outstanding": float(p["total_outstanding"])}
                for p in top_debtors
            ],
        }
