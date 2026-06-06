"""
Tax Engine — محرك الضرائب المصري
==================================
ضريبة القيمة المضافة (VAT)       → 14%
ضريبة الخصم والإضافة             → حسب نوع الخدمة
ضريبة الدخل على الموظفين         → شرائح ضريبية 2024
ضريبة الدخل على الشركات          → 22.5%
ختم الفاتورة الإلكترونية (ETA)   → API هيئة الضرائب
"""

from decimal import Decimal
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from enum import Enum


# ══════════════════════════════════════════════════════════
#  VAT (ضريبة القيمة المضافة)
# ══════════════════════════════════════════════════════════

class VATRate(Decimal, Enum):
    STANDARD = Decimal("14")     # معدل عام
    REDUCED  = Decimal("5")      # معدل مخفض (بعض السلع)
    ZERO     = Decimal("0")      # سلع وخدمات معفاة
    EXEMPT   = Decimal("0")      # معفاة بالقانون

# السلع المعفاة من ض.ق.م (أمثلة)
EXEMPT_CATEGORIES = {
    "basic_food",       # مواد غذائية أساسية
    "medicine",         # أدوية
    "education",        # تعليم
    "agricultural",     # منتجات زراعية خام
    "export",           # صادرات
}


@dataclass
class VATCalculation:
    base_amount: Decimal
    vat_rate: Decimal
    vat_amount: Decimal
    total_with_vat: Decimal
    is_inclusive: bool          # هل السعر شامل الضريبة؟
    tax_code: str               # كود الضريبة لـ ETA


def calculate_vat(
    amount: Decimal,
    vat_rate: Decimal = Decimal("14"),
    is_inclusive: bool = False,
    category: Optional[str] = None,
) -> VATCalculation:
    """
    حساب ض.ق.م
    is_inclusive=True  → السعر شامل الضريبة
    is_inclusive=False → الضريبة تُضاف فوق السعر
    """
    if category in EXEMPT_CATEGORIES:
        return VATCalculation(
            base_amount=amount, vat_rate=Decimal("0"),
            vat_amount=Decimal("0"), total_with_vat=amount,
            is_inclusive=is_inclusive, tax_code="V009"
        )

    if is_inclusive:
        # استخراج الأساس من السعر الشامل
        base = amount / (1 + vat_rate / 100)
        vat  = amount - base
    else:
        base = amount
        vat  = amount * vat_rate / 100

    tax_codes = {
        Decimal("14"): "T1",
        Decimal("5"):  "T2",
        Decimal("0"):  "V009",
    }

    return VATCalculation(
        base_amount=base.quantize(Decimal("0.01")),
        vat_rate=vat_rate,
        vat_amount=vat.quantize(Decimal("0.01")),
        total_with_vat=(base + vat).quantize(Decimal("0.01")),
        is_inclusive=is_inclusive,
        tax_code=tax_codes.get(vat_rate, "T1"),
    )


# ══════════════════════════════════════════════════════════
#  WITHHOLDING TAX (خصم وإضافة)
# ══════════════════════════════════════════════════════════

# معدلات الخصم والإضافة حسب الخدمة (قانون الضرائب المصري)
WITHHOLDING_RATES: Dict[str, Decimal] = {
    "rent":          Decimal("10"),     # إيجار
    "consulting":    Decimal("10"),     # استشارات
    "contracting":   Decimal("2"),      # مقاولات
    "commission":    Decimal("5"),      # عمولة
    "freelance":     Decimal("3"),      # أعمال حرة
    "advertising":   Decimal("5"),      # دعاية وإعلان
    "professional":  Decimal("10"),     # مهن حرة (محامي، طبيب)
    "transport":     Decimal("1"),      # نقل
    "other":         Decimal("1"),      # أخرى
}


def calculate_withholding(
    amount: Decimal,
    service_type: str,
    is_Egyptian_company: bool = True,
) -> Dict[str, Decimal]:
    """
    حساب ضريبة الخصم والإضافة
    """
    rate = WITHHOLDING_RATES.get(service_type, Decimal("1"))

    # الشركات الأجنبية معدلات مختلفة
    if not is_Egyptian_company:
        rate = max(rate, Decimal("20"))

    withholding = amount * rate / 100
    net_payment = amount - withholding

    return {
        "gross_amount": amount,
        "withholding_rate": rate,
        "withholding_amount": withholding.quantize(Decimal("0.01")),
        "net_payment": net_payment.quantize(Decimal("0.01")),
        "service_type": service_type,
    }


# ══════════════════════════════════════════════════════════
#  INCOME TAX — EMPLOYEES (ضريبة دخل الموظفين)
# ══════════════════════════════════════════════════════════

@dataclass
class IncomeTaxResult:
    gross_salary: Decimal
    annual_gross: Decimal
    personal_exemption: Decimal      # الإعفاء الشخصي
    taxable_income: Decimal          # الوعاء الضريبي
    tax_brackets: List[Dict]         # الشرائح المطبقة
    annual_tax: Decimal
    monthly_tax: Decimal
    effective_rate: Decimal          # المعدل الفعلي


def calculate_employee_income_tax(monthly_gross: Decimal) -> IncomeTaxResult:
    """
    حساب ضريبة الدخل الشهرية على الموظف
    طبقاً للتعديلات الضريبية المصرية 2024

    الشرائح السنوية:
    0      → 21,000  : 0%
    21,001 → 30,000  : 2.5%
    30,001 → 45,000  : 10%
    45,001 → 60,000  : 15%
    60,001 → 200,000 : 20%
    200,001→ 400,000 : 22.5%
    400,001→ +∞      : 25%
    """
    annual_gross = monthly_gross * 12

    # الإعفاء الشخصي السنوي
    PERSONAL_EXEMPTION = Decimal("15000")

    # خصم التأمينات الاجتماعية (11%) من الأساس قبل الضريبة
    social_deduction = monthly_gross * Decimal("0.11") * 12

    taxable_annual = max(Decimal("0"), annual_gross - PERSONAL_EXEMPTION - social_deduction)

    # شرائح الضريبة 2024
    brackets = [
        {"from": Decimal("0"),      "to": Decimal("21000"),  "rate": Decimal("0")},
        {"from": Decimal("21001"),  "to": Decimal("30000"),  "rate": Decimal("2.5")},
        {"from": Decimal("30001"),  "to": Decimal("45000"),  "rate": Decimal("10")},
        {"from": Decimal("45001"),  "to": Decimal("60000"),  "rate": Decimal("15")},
        {"from": Decimal("60001"),  "to": Decimal("200000"), "rate": Decimal("20")},
        {"from": Decimal("200001"), "to": Decimal("400000"), "rate": Decimal("22.5")},
        {"from": Decimal("400001"), "to": Decimal("999999999"), "rate": Decimal("25")},
    ]

    annual_tax = Decimal("0")
    applied_brackets = []
    remaining = taxable_annual

    for b in brackets:
        if remaining <= 0:
            break
        bracket_size = b["to"] - b["from"] + 1
        taxable_in_bracket = min(remaining, bracket_size)
        tax_in_bracket = taxable_in_bracket * b["rate"] / 100

        if taxable_in_bracket > 0:
            applied_brackets.append({
                "range": f"{float(b['from']):,.0f} — {float(b['to']):,.0f}",
                "rate": float(b["rate"]),
                "taxable": float(taxable_in_bracket),
                "tax": float(tax_in_bracket),
            })

        annual_tax += tax_in_bracket
        remaining -= taxable_in_bracket

    monthly_tax = annual_tax / 12
    effective_rate = (annual_tax / annual_gross * 100) if annual_gross > 0 else Decimal("0")

    return IncomeTaxResult(
        gross_salary=monthly_gross,
        annual_gross=annual_gross,
        personal_exemption=PERSONAL_EXEMPTION,
        taxable_income=taxable_annual,
        tax_brackets=applied_brackets,
        annual_tax=annual_tax.quantize(Decimal("0.01")),
        monthly_tax=monthly_tax.quantize(Decimal("0.01")),
        effective_rate=effective_rate.quantize(Decimal("0.01")),
    )


# ══════════════════════════════════════════════════════════
#  CORPORATE INCOME TAX (ضريبة دخل الشركات)
# ══════════════════════════════════════════════════════════

CORPORATE_TAX_RATE = Decimal("22.5")   # المعدل المصري 2024

def calculate_corporate_tax(
    profit_before_tax: Decimal,
    deductible_expenses: Decimal = Decimal("0"),
    non_deductible: Decimal = Decimal("0"),
) -> Dict[str, Any]:
    """
    حساب ضريبة دخل الشركات المصرية
    """
    taxable_profit = profit_before_tax - deductible_expenses + non_deductible
    taxable_profit = max(Decimal("0"), taxable_profit)

    tax = taxable_profit * CORPORATE_TAX_RATE / 100

    return {
        "profit_before_tax": float(profit_before_tax),
        "add_non_deductible": float(non_deductible),
        "less_deductible": float(deductible_expenses),
        "taxable_profit": float(taxable_profit),
        "tax_rate": float(CORPORATE_TAX_RATE),
        "corporate_tax": float(tax.quantize(Decimal("0.01"))),
        "profit_after_tax": float((profit_before_tax - tax).quantize(Decimal("0.01"))),
        "effective_rate": float((tax / profit_before_tax * 100).quantize(Decimal("0.01"))) if profit_before_tax > 0 else 0,
    }


# ══════════════════════════════════════════════════════════
#  VAT RETURN (إقرار ض.ق.م الشهري)
# ══════════════════════════════════════════════════════════

@dataclass
class VATReturn:
    period: str
    output_vat: Decimal       # ض.ق.م المحصلة على المبيعات
    input_vat: Decimal        # ض.ق.م المسترد على المشتريات
    net_vat: Decimal          # صافي ض.ق.م = output - input
    refund_due: bool          # هل يستحق استرداد؟
    payment_due: bool         # هل يستحق دفع؟


async def calculate_vat_return(
    db,
    tenant_id: str,
    from_date,
    to_date,
) -> Dict[str, Any]:
    """حساب إقرار ض.ق.م الشهري"""
    from sqlalchemy import select, func
    from app.models.accounting_models import Account, JournalLine, JournalEntry

    async def _get_vat(account_code: str) -> Decimal:
        result = await db.execute(
            select(func.coalesce(func.sum(JournalLine.credit_amount - JournalLine.debit_amount), 0))
            .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
            .join(Account, JournalLine.account_id == Account.id)
            .where(
                JournalLine.tenant_id == tenant_id,
                Account.code == account_code,
                JournalEntry.status == "posted",
                JournalEntry.entry_date >= from_date,
                JournalEntry.entry_date <= to_date,
            )
        )
        return Decimal(str(result.scalar() or 0))

    output_vat = await _get_vat(SYSTEM_ACCOUNTS["vat_payable"])     # 2120
    input_vat  = abs(await _get_vat(SYSTEM_ACCOUNTS["vat_receivable"]))  # 1160

    net_vat = output_vat - input_vat

    return {
        "period": f"{from_date.strftime('%Y-%m')}",
        "output_vat": float(output_vat),      # ض.ق.م على المبيعات
        "input_vat": float(input_vat),         # ض.ق.م على المشتريات
        "net_vat_due": float(max(Decimal("0"), net_vat)),
        "refund_due": net_vat < 0,
        "refund_amount": float(abs(net_vat)) if net_vat < 0 else 0,
        "submission_deadline": "15 من الشهر التالي",
        "notes": "يجب تقديم الإقرار على بوابة مصلحة الضرائب الإلكترونية",
    }


# ══════════════════════════════════════════════════════════
#  ETA E-INVOICE PAYLOAD BUILDER
# ══════════════════════════════════════════════════════════

def build_eta_invoice_payload(
    invoice,
    lines,
    issuer_tax_id: str,
    receiver_tax_id: Optional[str],
    receiver_name: str,
    receiver_address: str,
) -> Dict[str, Any]:
    """
    بناء payload الفاتورة الإلكترونية لـ ETA API
    يتوافق مع متطلبات هيئة الضرائب المصرية
    """
    eta_lines = []
    for ln in lines:
        vat = calculate_vat(ln.unit_price * ln.quantity, Decimal("14"))
        eta_lines.append({
            "description": ln.description,
            "itemType": "GS1",
            "itemCode": ln.product_id or "EG-NRS-001",
            "unitType": "EA",
            "quantity": float(ln.quantity),
            "unitValue": {
                "currencySold": "EGP",
                "amountEGP": float(ln.unit_price),
            },
            "salesTotal": float(ln.quantity * ln.unit_price),
            "discount": {"rate": float(ln.discount_pct), "amount": 0},
            "taxableItems": [{
                "taxType": "T1",
                "amount": float(vat.vat_amount),
                "subType": "V009",
                "rate": 14,
            }],
            "netTotal": float(vat.base_amount),
            "total": float(vat.total_with_vat),
        })

    return {
        "issuer": {
            "address": {"branchID": "0", "country": "EG", "governate": "Cairo", "regionCity": "Cairo", "street": ""},
            "type": "B",
            "id": issuer_tax_id,
            "name": "BE Unlimited Client",
        },
        "receiver": {
            "address": {"country": "EG", "governate": "", "regionCity": "", "street": receiver_address},
            "type": "B" if receiver_tax_id else "P",
            "id": receiver_tax_id or "",
            "name": receiver_name,
        },
        "documentType": "I",
        "documentTypeVersion": "1.0",
        "dateTimeIssued": invoice.issue_date.isoformat() if hasattr(invoice.issue_date, 'isoformat') else str(invoice.issue_date),
        "taxpayerActivityCode": "4999",
        "internalID": invoice.invoice_number,
        "invoiceLines": eta_lines,
        "taxTotals": [{"taxType": "T1", "amount": float(invoice.tax_amount)}],
        "totalDiscountAmount": float(invoice.discount),
        "totalSalesAmount": float(invoice.subtotal),
        "netAmount": float(invoice.subtotal),
        "totalAmount": float(invoice.total),
        "extraDiscountAmount": 0,
        "totalItemsDiscountAmount": 0,
    }


# ══════════════════════════════════════════════════════════
#  FAST API ENDPOINTS
# ══════════════════════════════════════════════════════════

from fastapi import APIRouter, Depends, Query
tax_router = APIRouter(prefix="/tax", tags=["Tax Engine"])


@tax_router.get("/vat/calculate")
async def api_calculate_vat(
    amount: Decimal = Query(...),
    rate: Decimal = Query(Decimal("14")),
    inclusive: bool = Query(False),
    user: dict = Depends(require_permission("accounts:read")),
):
    result = calculate_vat(amount, rate, inclusive)
    return {
        "base_amount": float(result.base_amount),
        "vat_rate": float(result.vat_rate),
        "vat_amount": float(result.vat_amount),
        "total": float(result.total_with_vat),
        "tax_code": result.tax_code,
    }


@tax_router.get("/withholding/calculate")
async def api_withholding(
    amount: Decimal = Query(...),
    service_type: str = Query("other"),
    user: dict = Depends(require_permission("accounts:read")),
):
    return calculate_withholding(amount, service_type)


@tax_router.get("/income-tax/employee")
async def api_employee_tax(
    monthly_gross: Decimal = Query(...),
    user: dict = Depends(require_permission("hr:read")),
):
    result = calculate_employee_income_tax(monthly_gross)
    return {
        "monthly_gross": float(result.gross_salary),
        "monthly_tax": float(result.monthly_tax),
        "annual_tax": float(result.annual_tax),
        "effective_rate_pct": float(result.effective_rate),
        "taxable_income": float(result.taxable_income),
        "tax_brackets": result.tax_brackets,
    }


@tax_router.get("/corporate-tax")
async def api_corporate_tax(
    profit: Decimal = Query(...),
    user: dict = Depends(require_permission("accounts:read")),
):
    return calculate_corporate_tax(profit)


@tax_router.get("/vat-return")
async def api_vat_return(
    from_date: str = Query(...),
    to_date: str = Query(...),
    user: dict = Depends(require_permission("accounts:read")),
    db = Depends(get_db),
):
    from datetime import datetime, timezone
    tz = timezone.utc
    fd = datetime.strptime(from_date, "%Y-%m-%d").replace(tzinfo=tz)
    td = datetime.strptime(to_date, "%Y-%m-%d").replace(hour=23, minute=59, tzinfo=tz)
    return await calculate_vat_return(db, user["tenant_id"], fd, td)


# Fix missing import
from app.core.permissions import require_permission
from app.db.session import get_db
from app.accounting.engine.chart_of_accounts import SYSTEM_ACCOUNTS
