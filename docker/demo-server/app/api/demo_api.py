"""
Demo API Router — كل endpoints الـ Demo
=========================================
يخدم الـ Frontend بالبيانات الجاهزة
مع JWT authentication خفيفة للـ Demo
"""

import hashlib
import json
import random
from datetime import datetime, timezone, timedelta, date
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Header
from pydantic import BaseModel

from app.seed.demo_seeder import get_company_data, get_all_companies, _store

api_router = APIRouter()


# ══════════════════════════════════════════════════════════
#  AUTH
# ══════════════════════════════════════════════════════════

class LoginRequest(BaseModel):
    username: str
    password: str
    company_slug: str

def _make_token(user: dict, company: dict) -> str:
    """Demo JWT-like token (not for production)"""
    payload = f"{user['id']}:{company['id']}:{user['role']}"
    return hashlib.sha256(f"demo_secret_{payload}".encode()).hexdigest()

def _get_user_from_token(token: str, company_id: str) -> Optional[dict]:
    """Verify demo token"""
    data = _store.get(company_id, {})
    users = data.get("users", [])
    for user in users:
        expected = _make_token(user, {"id": company_id})
        if expected == token:
            return user
    return None

def _auth(authorization: str = None, x_company: str = None):
    """Simple demo auth dependency"""
    if not authorization or not x_company:
        raise HTTPException(401, "غير مصرح — سجّل دخولك أولاً")
    token = authorization.replace("Bearer ", "")
    user = _get_user_from_token(token, x_company)
    if not user:
        raise HTTPException(401, "جلسة منتهية — أعد تسجيل الدخول")
    return user, x_company


@api_router.get("/companies")
async def list_companies():
    """كل الشركات المتاحة للـ Demo"""
    return {
        "companies": [
            {
                "id": c["id"],
                "name": c["name"],
                "slug": c["slug"],
                "sector": c["sector"],
                "plan": c["plan"],
                "color": c.get("color", "#1a6bff"),
                "demo_users": [
                    {"username": u["username"], "password": "demo2026", "role": u["role"], "name": u["name"]}
                    for u in c["users"]
                ],
            }
            for c in get_all_companies()
        ]
    }


@api_router.post("/auth/login")
async def demo_login(body: LoginRequest):
    """تسجيل دخول Demo"""
    # Find company by slug
    company = None
    company_id = None
    for cid, data in _store.items():
        if data["company"]["slug"] == body.company_slug or cid == body.company_slug:
            company = data["company"]
            company_id = cid
            break

    if not company:
        raise HTTPException(404, "الشركة غير موجودة")

    # Find user
    users = _store[company_id].get("users", [])
    user = None
    for u in users:
        check = hashlib.sha256(f"demo_salt_{body.password}".encode()).hexdigest()[:20]
        if u["username"] == body.username and u["password_hash"] == check:
            user = u
            break

    if not user:
        raise HTTPException(401, "اسم المستخدم أو كلمة المرور غير صحيحة\n💡 كلمة السر: demo2026")

    token = _make_token(user, company)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
            "email": user["email"],
        },
        "company": {
            "id": company_id,
            "name": company["name"],
            "sector": company["sector"],
            "plan": company["plan"],
            "color": company.get("color", "#1a6bff"),
        },
        "note": "⚠️ هذا حساب تجريبي — البيانات تُحذف كل 24 ساعة",
    }


# ══════════════════════════════════════════════════════════
#  DASHBOARD KPIs
# ══════════════════════════════════════════════════════════

@api_router.get("/dashboard/kpis")
async def get_kpis(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    kpis = data.get("kpis", {})
    chart = data.get("chart_data", {})
    alerts = data.get("alerts", [])

    return {
        "kpis": [
            {"key": "revenue_month",  "label": "إيرادات الشهر",    "value": f"{kpis.get('revenue_month',0):,.0f}", "unit": "جنيه", "change": f"+{kpis.get('growth_mom',0):.1f}٪", "up": kpis.get('growth_mom',0) > 0, "icon": "💰", "color": "#38a3ff", "pct": 78},
            {"key": "invoices_today", "label": "فواتير اليوم",     "value": str(kpis.get("invoices_today",0)),    "unit": "فاتورة","change": "+٧.٢٪",  "up": True,  "icon": "🧾", "color": "#00c896", "pct": 63},
            {"key": "receivables",    "label": "مديونية العملاء",  "value": f"{kpis.get('total_receivables',0):,.0f}","unit":"جنيه","change": "-٢.١٪", "up": False, "icon": "💳", "color": "#ffaa00", "pct": 55},
            {"key": "cash_position",  "label": "السيولة الإجمالية","value": f"{kpis.get('cash_on_hand',0)+kpis.get('bank_balance',0):,.0f}","unit":"جنيه","change":"+٤.٨٪","up":True,"icon":"🏦","color":"#a855f7","pct":72},
            {"key": "employees",      "label": "موظفون نشطون",     "value": str(kpis.get("employees_active",0)),  "unit":"موظف",  "change": "٠٪",      "up": True,  "icon": "👥", "color": "#ec4899", "pct": 90},
            {"key": "stock_value",    "label": "قيمة المخزون",     "value": f"{kpis.get('stock_value',0):,.0f}",  "unit": "جنيه", "change": "+١.٢٪",  "up": True,  "icon": "📦", "color": "#ef4444", "pct": 67},
        ],
        "chart": chart,
        "alerts": alerts[:4],
        "last_updated": datetime.now(timezone.utc).isoformat(),
    }


# ══════════════════════════════════════════════════════════
#  SALES
# ══════════════════════════════════════════════════════════

@api_router.get("/sales/invoices")
async def get_invoices(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    status: str = Query(None),
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    invoices = data.get("invoices", [])

    if status:
        invoices = [i for i in invoices if i["status"] == status]

    # Sort by date descending
    invoices = sorted(invoices, key=lambda x: x["issue_date"], reverse=True)
    total = len(invoices)
    start = (page - 1) * page_size
    page_data = invoices[start:start + page_size]

    # Add customer name
    customers = {c["id"]: c["name"] for c in data.get("customers", [])}
    for inv in page_data:
        inv["customer_name"] = customers.get(inv["party_id"], "عميل")

    return {
        "total": total,
        "page": page,
        "pages": -(-total // page_size),
        "data": page_data,
        "summary": {
            "total_revenue": sum(i["total"] for i in invoices),
            "total_collected": sum(i["paid_amount"] for i in invoices),
            "outstanding": sum(i["total"] - i["paid_amount"] for i in invoices),
            "paid_count": sum(1 for i in invoices if i["status"] == "paid"),
            "overdue_count": sum(1 for i in invoices if i["status"] == "overdue"),
        }
    }


@api_router.get("/sales/dashboard")
async def sales_dashboard(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    kpis = data.get("kpis", {})
    invoices = data.get("invoices", [])
    customers = data.get("customers", [])

    today = date.today()
    this_month = [i for i in invoices if i["issue_date"][:7] == str(today)[:7]]
    last_month_start = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    last_month = [i for i in invoices if i["issue_date"][:7] == str(last_month_start)[:7]]

    this_rev = sum(i["total"] for i in this_month)
    last_rev = sum(i["total"] for i in last_month)
    growth = ((this_rev - last_rev) / last_rev * 100) if last_rev > 0 else 0

    return {
        "revenue_this_month": round(this_rev, 2),
        "revenue_last_month": round(last_rev, 2),
        "growth_pct": round(growth, 1),
        "invoices_this_month": len(this_month),
        "avg_invoice_value": round(this_rev / len(this_month), 2) if this_month else 0,
        "top_customers": sorted(customers, key=lambda x: x["balance"], reverse=True)[:5],
        "overdue_amount": sum(i["total"] - i["paid_amount"] for i in invoices if i["status"] == "overdue"),
    }


# ══════════════════════════════════════════════════════════
#  WAREHOUSE / INVENTORY
# ══════════════════════════════════════════════════════════

@api_router.get("/warehouse/products")
async def get_products(
    search: str = Query(None),
    status: str = Query(None),
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    products = data.get("products", [])

    if search:
        products = [p for p in products if search in p["name"] or search in p["sku"]]
    if status:
        products = [p for p in products if p["status"] == status]

    return {
        "total": len(products),
        "critical": sum(1 for p in products if p["status"] == "err"),
        "warning": sum(1 for p in products if p["status"] == "warn"),
        "healthy": sum(1 for p in products if p["status"] == "ok"),
        "total_stock_value": sum(p["qty"] * p["cost_price"] for p in products),
        "products": products,
    }


@api_router.get("/warehouse/alerts")
async def stock_alerts(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    products = data.get("products", [])

    alerts = []
    for p in products:
        if p["qty"] <= 0:
            alerts.append({**p, "alert_level": "critical", "message": f"نفد المخزون — {p['name']}"})
        elif p["qty"] <= p["reorder_level"]:
            alerts.append({**p, "alert_level": "warning", "message": f"مخزون منخفض — {p['name']} ({p['qty']} متبقي)"})

    return {"count": len(alerts), "alerts": sorted(alerts, key=lambda x: x["qty"])}


# ══════════════════════════════════════════════════════════
#  ACCOUNTING
# ══════════════════════════════════════════════════════════

@api_router.get("/accounting/journal-entries")
async def get_journal_entries(
    page: int = Query(1, ge=1),
    page_size: int = Query(20),
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    entries = sorted(data.get("journal_entries", []), key=lambda x: x["entry_date"], reverse=True)
    total = len(entries)
    page_data = entries[(page-1)*page_size:page*page_size]
    return {"total": total, "page": page, "data": page_data}


@api_router.get("/accounting/trial-balance")
async def trial_balance(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    kpis = data.get("kpis", {})

    accounts = [
        {"code":"1110","name":"الصندوق",            "type":"asset",    "debit":kpis.get("cash_on_hand",0),     "credit":0},
        {"code":"1120","name":"البنك",               "type":"asset",    "debit":kpis.get("bank_balance",0),    "credit":0},
        {"code":"1130","name":"العملاء",             "type":"asset",    "debit":kpis.get("total_receivables",0),"credit":0},
        {"code":"1140","name":"المخزون",             "type":"asset",    "debit":kpis.get("stock_value",0),     "credit":0},
        {"code":"2110","name":"الموردون",            "type":"liability","debit":0,"credit":kpis.get("total_payables",0)},
        {"code":"2120","name":"ض.ق.م محصلة",         "type":"liability","debit":0,"credit":round(kpis.get("revenue_month",0)*0.123,0)},
        {"code":"3100","name":"رأس المال",           "type":"equity",   "debit":0,"credit":round(kpis.get("revenue_ytd",0)*0.3,0)},
        {"code":"4110","name":"إيرادات المبيعات",   "type":"revenue",  "debit":0,"credit":kpis.get("revenue_ytd",0)},
        {"code":"5110","name":"الرواتب والأجور",     "type":"expense",  "debit":round(kpis.get("revenue_ytd",0)*0.18,0),"credit":0},
        {"code":"5120","name":"الإيجار",             "type":"expense",  "debit":round(kpis.get("revenue_ytd",0)*0.04,0),"credit":0},
        {"code":"6100","name":"تكلفة المبيعات",      "type":"cogs",     "debit":round(kpis.get("revenue_ytd",0)*0.55,0),"credit":0},
    ]

    total_dr = sum(a["debit"] for a in accounts)
    total_cr = sum(a["credit"] for a in accounts)

    return {
        "accounts": accounts,
        "totals": {
            "total_debit": round(total_dr, 2),
            "total_credit": round(total_cr, 2),
            "is_balanced": abs(total_dr - total_cr) < 1,
        },
        "as_of_date": str(date.today()),
    }


@api_router.get("/accounting/profit-loss")
async def profit_loss(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    kpis = data.get("kpis", {})
    rev = kpis.get("revenue_ytd", 1000000)

    return {
        "period": f"يناير — {date.today().strftime('%B')} {date.today().year}",
        "revenue": {"product_sales": round(rev*0.85,0), "service_sales": round(rev*0.15,0), "net_revenue": rev},
        "cogs": round(rev * 0.55, 0),
        "gross_profit": round(rev * 0.45, 0),
        "gross_margin_pct": 45.0,
        "operating_expenses": {
            "salaries": round(rev*0.18,0),
            "rent": round(rev*0.04,0),
            "utilities": round(rev*0.02,0),
            "marketing": round(rev*0.03,0),
            "depreciation": round(rev*0.02,0),
            "total": round(rev*0.29,0),
        },
        "operating_profit": round(rev * 0.16, 0),
        "financial_expenses": round(rev * 0.01, 0),
        "profit_before_tax": round(rev * 0.15, 0),
        "income_tax": round(rev * 0.15 * 0.225, 0),
        "net_profit": round(rev * 0.15 * 0.775, 0),
        "net_margin_pct": round(0.15 * 0.775 * 100, 1),
    }


# ══════════════════════════════════════════════════════════
#  HR
# ══════════════════════════════════════════════════════════

@api_router.get("/hr/employees")
async def get_employees(
    search: str = Query(None),
    department: str = Query(None),
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    employees = data.get("employees", [])

    if search:
        employees = [e for e in employees if search in e["full_name"] or search in e.get("department","")]
    if department:
        employees = [e for e in employees if e.get("department") == department]

    return {
        "total": len(employees),
        "active": sum(1 for e in employees if e["status"] == "active"),
        "on_leave": sum(1 for e in employees if e["status"] == "leave"),
        "total_monthly_salaries": sum(e["total_package"] for e in employees if e["status"] == "active"),
        "employees": employees,
    }


@api_router.get("/hr/payroll/preview")
async def payroll_preview(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    employees = [e for e in data.get("employees", []) if e["status"] == "active"]

    payroll = []
    total_gross = total_net = total_tax = total_si = 0

    for e in employees:
        gross = e["total_package"]
        si_emp = round(e["base_salary"] * 0.11, 2)
        taxable = gross - si_emp - 1250
        income_tax = round(max(0, taxable * 0.10), 2) if taxable > 0 else 0
        net = round(gross - si_emp - income_tax, 2)

        total_gross += gross
        total_net += net
        total_tax += income_tax
        total_si += si_emp

        payroll.append({
            "emp_code": e["emp_code"],
            "name": e["full_name"],
            "department": e["department"],
            "gross": gross,
            "social_insurance": si_emp,
            "income_tax": income_tax,
            "net": net,
        })

    return {
        "period": date.today().strftime("%B %Y"),
        "employee_count": len(payroll),
        "total_gross": round(total_gross, 2),
        "total_net": round(total_net, 2),
        "total_income_tax": round(total_tax, 2),
        "total_social_insurance": round(total_si, 2),
        "payroll": payroll,
    }


# ══════════════════════════════════════════════════════════
#  FLEET
# ══════════════════════════════════════════════════════════

@api_router.get("/fleet/vehicles")
async def get_fleet(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    fleet = data.get("fleet", [])

    if not fleet:
        return {"message": "لا يوجد أسطول في هذه الشركة", "vehicles": []}

    return {
        "total": len(fleet),
        "active": sum(1 for v in fleet if v["status"] == "active"),
        "maintenance": sum(1 for v in fleet if v["status"] == "maintenance"),
        "idle": sum(1 for v in fleet if v["status"] == "idle"),
        "total_deliveries_today": sum(v.get("deliveries_today", 0) for v in fleet),
        "vehicles": fleet,
    }


# ══════════════════════════════════════════════════════════
#  AI INSIGHTS (Demo)
# ══════════════════════════════════════════════════════════

@api_router.get("/ai/insights")
async def ai_insights(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    kpis = data.get("kpis", {})
    products = data.get("products", [])

    critical_products = [p for p in products if p["status"] == "err"]
    low_products = [p for p in products if p["status"] == "warn"]

    insights = []
    warnings = []

    # Sales forecast
    growth = kpis.get("growth_mom", 5)
    if growth > 0:
        insights.append(f"📈 توقع AI: نمو {growth:.1f}٪ الشهر القادم بناءً على نمط المبيعات")
    else:
        warnings.append(f"📉 تحذير AI: انخفاض متوقع {abs(growth):.1f}٪ — راجع استراتيجية المبيعات")

    # Stock intelligence
    if critical_products:
        warnings.append(f"🔴 {len(critical_products)} أصناف نفد مخزونها — يُنصح بطلب فوري")
    if low_products:
        warnings.append(f"🟡 {len(low_products)} أصناف بمخزون منخفض — ابدأ إجراءات الطلب")

    # Cash flow
    cash = kpis.get("cash_on_hand", 0) + kpis.get("bank_balance", 0)
    monthly = kpis.get("revenue_month", 1) * 0.6
    runway = cash / monthly if monthly > 0 else 99
    if runway < 2:
        warnings.append(f"⚠️ السيولة تكفي لـ {runway:.0f} شهر فقط — حصّل الديون فوراً")
    else:
        insights.append(f"✅ السيولة النقدية كافية لـ {runway:.0f} أشهر عمل")

    # Receivables
    overdue = kpis.get("overdue_receivables", 0)
    total_rec = kpis.get("total_receivables", 1)
    if total_rec > 0 and overdue / total_rec > 0.3:
        warnings.append(f"⚠️ {overdue/total_rec*100:.0f}٪ من المديونية متأخرة — راجع التحصيل")

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "insights": insights,
        "warnings": warnings,
        "smart_alerts": [
            {
                "type": "forecast",
                "title": "توقع مبيعات الشهر القادم",
                "value": f"{kpis.get('revenue_month',0)*1.18:,.0f} جنيه",
                "confidence": "٩١٪",
                "model": "Prophet + XGBoost",
            },
            {
                "type": "reorder",
                "title": "أصناف تحتاج إعادة طلب",
                "value": f"{len(critical_products) + len(low_products)} صنف",
                "urgency": "high" if critical_products else "medium",
            },
        ],
    }


# ══════════════════════════════════════════════════════════
#  REPORTS
# ══════════════════════════════════════════════════════════

@api_router.get("/reports/summary")
async def reports_summary(
    authorization: str = Header(None),
    x_company: str = Header(None),
):
    user, cid = _auth(authorization, x_company)
    data = get_company_data(cid)
    kpis = data.get("kpis", {})
    chart = data.get("chart_data", {})

    return {
        "financial_summary": {
            "revenue_ytd": kpis.get("revenue_ytd", 0),
            "revenue_month": kpis.get("revenue_month", 0),
            "gross_margin_pct": 45.2,
            "net_margin_pct": 11.6,
        },
        "chart_data": chart,
        "top_metrics": {
            "best_month": "مارس",
            "best_day": "الثلاثاء",
            "avg_daily_revenue": round(kpis.get("revenue_month", 0) / 26, 0),
            "collection_rate_pct": 87,
        },
    }
