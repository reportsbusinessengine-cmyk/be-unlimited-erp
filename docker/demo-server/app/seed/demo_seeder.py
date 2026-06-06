"""
Demo Data Seeder — بيانات Demo احترافية
=========================================
يولّد بيانات واقعية وغنية لـ 4 شركات:
1. مجموعة النيل للتوزيع       → توزيع + أسطول
2. مستشفى النور الطبية         → مستشفيات
3. شركة الدلتا للمقاولات       → مقاولات + مشاريع
4. مصنع الأمل للصناعات         → تصنيع + إنتاج

البيانات تشمل:
- 6 أشهر من الفواتير والمبيعات
- موظفون بأقسام ورواتب حقيقية
- مخزون بمستويات متنوعة (حرج، طبيعي، فائض)
- قيود محاسبية مترحلة
- أسطول مركبات بمواقع GPS
- تنبيهات ذكية فعلية
"""

import json
import random
import hashlib
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Any
import asyncio
import logging

logger = logging.getLogger(__name__)

# ── In-Memory Store (للـ Demo بدون DB حقيقية) ─────────────
_store: Dict[str, Any] = {}
_seed_time: datetime = None


class DemoSeeder:

    COMPANIES = [
        {
            "id": "nile",
            "name": "مجموعة النيل للتوزيع",
            "slug": "nile-dist",
            "sector": "distribution",
            "plan": "Enterprise",
            "users": [
                {"username": "admin",  "password": "demo2026", "name": "أحمد المدير",     "role": "admin"},
                {"username": "sales",  "password": "demo2026", "name": "خالد أحمد",       "role": "sales_rep"},
                {"username": "store",  "password": "demo2026", "name": "محمد المخزن",     "role": "warehouse_mgr"},
                {"username": "driver", "password": "demo2026", "name": "سامي السائق",     "role": "fleet_driver"},
                {"username": "acct",   "password": "demo2026", "name": "منى المحاسبة",    "role": "accountant"},
            ],
            "branches": ["القاهرة - المركز الرئيسي", "الجيزة", "الإسكندرية"],
            "color": "#1a6bff",
        },
        {
            "id": "nour",
            "name": "مستشفى النور الطبية",
            "slug": "nour-hospital",
            "sector": "hospital",
            "plan": "Professional",
            "users": [
                {"username": "doctor", "password": "demo2026", "name": "د. منى علي",      "role": "admin"},
                {"username": "nurse",  "password": "demo2026", "name": "سارة التمريض",   "role": "viewer"},
                {"username": "billing","password": "demo2026", "name": "حسن الفواتير",    "role": "accountant"},
            ],
            "branches": ["الإسكندرية - الرئيسي"],
            "color": "#14b8a6",
        },
        {
            "id": "delta",
            "name": "شركة الدلتا للمقاولات",
            "slug": "delta-construction",
            "sector": "construction",
            "plan": "Enterprise",
            "users": [
                {"username": "pm",     "password": "demo2026", "name": "أشرف حسن",       "role": "admin"},
                {"username": "eng",    "password": "demo2026", "name": "م. كريم عمر",    "role": "manager"},
                {"username": "fin",    "password": "demo2026", "name": "نور المالية",    "role": "accountant"},
            ],
            "branches": ["الجيزة - الرئيسي", "القاهرة الجديدة"],
            "color": "#ef4444",
        },
        {
            "id": "amal",
            "name": "مصنع الأمل للصناعات",
            "slug": "amal-factory",
            "sector": "manufacturing",
            "plan": "Professional",
            "users": [
                {"username": "plant",  "password": "demo2026", "name": "نور الدين فارس", "role": "admin"},
                {"username": "prod",   "password": "demo2026", "name": "عمر الإنتاج",   "role": "manager"},
                {"username": "qc",     "password": "demo2026", "name": "هنا الجودة",     "role": "viewer"},
            ],
            "branches": ["المنصورة - المصنع الرئيسي"],
            "color": "#f59e0b",
        },
    ]

    def _hash_pass(self, p: str) -> str:
        return hashlib.sha256(f"demo_salt_{p}".encode()).hexdigest()[:20]

    def _rand_date(self, days_back: int = 180) -> date:
        return date.today() - timedelta(days=random.randint(0, days_back))

    def _rand_amount(self, mn: float, mx: float) -> float:
        return round(random.uniform(mn, mx), 2)

    async def seed_all(self, reset: bool = False):
        global _store, _seed_time
        if reset:
            _store = {}
        _seed_time = datetime.now(timezone.utc)

        for company in self.COMPANIES:
            cid = company["id"]
            _store[cid] = {
                "company": company,
                "users": self._seed_users(company),
                "products": self._seed_products(company),
                "customers": self._seed_customers(company),
                "suppliers": self._seed_suppliers(company),
                "employees": self._seed_employees(company),
                "invoices": self._seed_invoices(company),
                "purchase_orders": self._seed_purchase_orders(company),
                "fleet": self._seed_fleet(company),
                "journal_entries": self._seed_journal_entries(company),
                "projects": self._seed_projects(company),
                "kpis": self._calc_kpis(company),
                "alerts": self._seed_alerts(company),
                "chart_data": self._seed_chart_data(),
            }
            logger.info(f"✅ Seeded: {company['name']}")

    def _seed_users(self, company: dict) -> List[dict]:
        return [
            {
                "id": f"{company['id']}-{u['username']}",
                "tenant_id": company["id"],
                "username": u["username"],
                "password_hash": self._hash_pass(u["password"]),
                "full_name": u["name"],
                "role": u["role"],
                "email": f"{u['username']}@{company['slug']}.com",
                "is_active": True,
                "last_login": datetime.now(timezone.utc).isoformat(),
            }
            for u in company["users"]
        ]

    def _seed_products(self, company: dict) -> List[dict]:
        products_by_sector = {
            "distribution": [
                ("زيت نباتي ٥ لتر",       "SKU-001", "غذائي",     85,  120, 1240, 200, "ok"),
                ("سكر أبيض ٢ كجم",         "SKU-002", "غذائي",     42,   65,   88, 150, "warn"),
                ("أرز بسمتي ٥ كجم",        "SKU-003", "غذائي",    110,  160,   12, 100, "err"),
                ("شاي أسود ٢٠٠ جم",         "SKU-004", "غذائي",     28,   45,  560,  80, "ok"),
                ("معجون طماطم ٤٠٠ جم",     "SKU-005", "غذائي",     18,   28,  340,  60, "ok"),
                ("مكرونة ٥٠٠ جم",           "SKU-006", "غذائي",     12,   20,    0,  50, "err"),
                ("زيت ذرة ١ لتر",           "SKU-007", "غذائي",     52,   75,  920, 120, "ok"),
                ("ملح ١ كجم",               "SKU-008", "غذائي",      8,   15, 1800, 200, "ok"),
                ("صابون جسم",               "SKU-009", "منظفات",    22,   35,  230,  40, "ok"),
                ("منظف أرضيات ١ لتر",       "SKU-010", "منظفات",    35,   55,   68,  90, "warn"),
            ],
            "hospital": [
                ("كمامة طبية N95",         "MED-001", "طبي",      120,  180,    0,  80, "err"),
                ("قفازات لاتكس S",          "MED-002", "طبي",       45,   75,  480,  60, "ok"),
                ("محلول كحول ٧٠٪",          "MED-003", "طبي",       35,   55,  340,  50, "ok"),
                ("سرنجة ٥ مل",              "MED-004", "طبي",        8,   15, 2400, 500, "ok"),
                ("شاش طبي ١٠×١٠",           "MED-005", "طبي",       25,   40,   22,  30, "warn"),
                ("بلاستر شفاف",             "MED-006", "طبي",       18,   28,  890, 100, "ok"),
            ],
            "construction": [
                ("حديد تسليح ٨ مم",         "CON-001", "مواد بناء",  4500, 5200,  48,  20, "ok"),
                ("أسمنت كيس ٥٠ كجم",        "CON-002", "مواد بناء",    85,  110,  320,  50, "ok"),
                ("طوب أحمر (ألف)",          "CON-003", "مواد بناء",  1200, 1500,   15,  10, "warn"),
                ("رمل ناعم (م٣)",           "CON-004", "مواد بناء",   180,  220,  200,  30, "ok"),
                ("بلاط سيراميك (م٢)",       "CON-005", "تشطيب",      120,  180,   80,  20, "ok"),
                ("دهان أبيض ٢٠ لتر",        "CON-006", "تشطيب",      380,  520,    0,  10, "err"),
            ],
            "manufacturing": [
                ("بولي إيثيلين خام",         "RAW-001", "مواد خام",  12000, 14000, 2400, 500, "ok"),
                ("صبغ أزرق صناعي",           "RAW-002", "مواد خام",   8500,  9500,   80, 100, "warn"),
                ("عبوة بلاستيك ١ لتر",      "FIN-001", "منتج تام",    0.8,   1.5, 8400, 1000, "ok"),
                ("عبوة بلاستيك ٥ لتر",      "FIN-002", "منتج تام",    2.5,   4.2, 3200,  500, "ok"),
                ("غطاء بلاستيك",             "FIN-003", "منتج تام",    0.3,   0.6,  560,  200, "ok"),
                ("عبوة خاصة بالعميل",        "FIN-004", "منتج تام",    5.0,   8.0,    0,   50, "err"),
            ],
        }
        sector = company.get("sector", "distribution")
        items = products_by_sector.get(sector, products_by_sector["distribution"])
        return [
            {
                "id": f"{company['id']}-{item[1]}",
                "tenant_id": company["id"],
                "sku": item[1],
                "name": item[0],
                "category": item[2],
                "cost_price": item[3],
                "sale_price": item[4],
                "qty": item[5],
                "reorder_level": item[6],
                "status": item[7],
                "unit": "وحدة",
                "tax_rate": 14,
            }
            for item in items
        ]

    def _seed_customers(self, company: dict) -> List[dict]:
        customers = [
            ("شركة النيل التجارية",       "501234567", "القاهرة",     150000, 48000),
            ("مؤسسة الشرق للتوزيع",       "502345678", "الجيزة",       80000, 22000),
            ("سوبر ماركت الأمل",          "503456789", "الإسكندرية",   60000, 15000),
            ("شركة الخليج للتجارة",       "504567890", "المنصورة",     120000, 38000),
            ("مجموعة السويس التجارية",    "505678901", "السويس",        45000,  8000),
            ("شركة المستقبل",             "506789012", "أسيوط",         35000,     0),
            ("مؤسسة النهضة",             "507890123", "طنطا",          28000,  5500),
        ]
        return [
            {
                "id": f"{company['id']}-CUS-{i+1:03d}",
                "tenant_id": company["id"],
                "name": c[0],
                "tax_id": c[1],
                "city": c[2],
                "credit_limit": c[3],
                "balance": c[4],
                "party_type": "customer",
                "is_active": True,
            }
            for i, c in enumerate(customers)
        ]

    def _seed_suppliers(self, company: dict) -> List[dict]:
        suppliers = [
            ("مصنع الدلتا للمواد",         "601234567", "المنصورة",   500000),
            ("شركة الأمل للأغذية",         "602345678", "القاهرة",    300000),
            ("مستلزمات الطب الحديث",       "603456789", "الإسكندرية", 200000),
            ("شركة النور للمواد الخام",    "604567890", "طنطا",        150000),
            ("مؤسسة القاهرة للتوريد",      "605678901", "القاهرة",    400000),
        ]
        return [
            {
                "id": f"{company['id']}-SUP-{i+1:03d}",
                "tenant_id": company["id"],
                "name": s[0],
                "tax_id": s[1],
                "city": s[2],
                "credit_limit": s[3],
                "party_type": "supplier",
                "is_active": True,
            }
            for i, s in enumerate(suppliers)
        ]

    def _seed_employees(self, company: dict) -> List[dict]:
        employees_by_sector = {
            "distribution": [
                ("أحمد محمد سالم",    "تقنية المعلومات",    "مدير النظام",       12000, 2000, 1500),
                ("منى حسن أحمد",      "الحسابات",          "محاسب أول",          9500,  1000, 1000),
                ("خالد عبد الله",     "المبيعات",           "مدير مبيعات",        11000, 1500, 1500),
                ("سارة إبراهيم",      "الموارد البشرية",   "مسؤول توظيف",         8000,  800,  800),
                ("محمد علي حسين",     "الأسطول",            "سائق أول",            6500,  500,  800),
                ("نور الدين فارس",    "المستودعات",         "مسؤول مخازن",         7500,  700,  800),
                ("هنا محمود",         "التسويق",            "مسؤول رقمي",          7500,  600,  800),
                ("أشرف كرم",          "المبيعات",           "مندوب مبيعات",        6000,  400,  600),
                ("سامي رأفت",         "الأسطول",            "سائق",                5500,  400,  600),
                ("عمر فاروق",         "المبيعات",           "مندوب مبيعات",        6000,  400,  600),
            ],
            "hospital": [
                ("د. منى علي",        "الإدارة",            "مدير طبي",           18000, 3000, 2000),
                ("د. أحمد حسن",      "الطوارئ",            "طبيب طوارئ",         16000, 2500, 2000),
                ("سارة محمد",        "التمريض",             "رئيس تمريض",          9000, 1000, 1000),
                ("حسن الفواتير",      "الحسابات",           "محاسب",               8000,  800,  800),
                ("ليلى يوسف",        "الصيدلية",            "صيدلانية",           10000, 1200, 1000),
            ],
            "construction": [
                ("أشرف حسن",          "الإدارة",            "مدير عام",           20000, 3000, 2000),
                ("م. كريم عمر",       "الهندسة",            "مهندس مشاريع",       14000, 2000, 1500),
                ("نور المالية",       "الحسابات",           "مدير مالي",          12000, 1500, 1500),
                ("طارق الموقع",       "التنفيذ",             "مشرف موقع",           9000, 1000, 1000),
                ("وليد المشتريات",    "المشتريات",           "مسؤول مشتريات",       8500,  800,  800),
            ],
            "manufacturing": [
                ("نور الدين فارس",    "الإنتاج",            "مشرف إنتاج",          9000, 1000, 1000),
                ("عمر الإنتاج",       "الإنتاج",            "مشغل خط",             6500,  500,  600),
                ("هنا الجودة",        "مراقبة الجودة",      "مسؤول جودة",          8000,  800,  800),
                ("سامي الصيانة",      "الصيانة",            "فني صيانة",           7000,  600,  700),
                ("منى الحسابات",      "الحسابات",           "محاسبة",              8500,  800,  800),
            ],
        }
        sector = company.get("sector", "distribution")
        items = employees_by_sector.get(sector, employees_by_sector["distribution"])
        statuses = ["active"] * 8 + ["leave", "active"]
        return [
            {
                "id": f"{company['id']}-EMP-{i+1:03d}",
                "tenant_id": company["id"],
                "emp_code": f"EMP-{i+1:03d}",
                "full_name": e[0],
                "department": e[1],
                "position": e[2],
                "base_salary": e[3],
                "housing_allowance": e[4],
                "transport_allowance": e[5],
                "total_package": e[3] + e[4] + e[5],
                "hire_date": str(date.today() - timedelta(days=random.randint(180, 2000))),
                "status": statuses[i % len(statuses)],
                "phone": f"01{random.randint(0,2)}{random.randint(10000000,99999999)}",
            }
            for i, e in enumerate(items)
        ]

    def _seed_invoices(self, company: dict) -> List[dict]:
        """6 أشهر من الفواتير"""
        invoices = []
        customers = ["CUS-001","CUS-002","CUS-003","CUS-004","CUS-005","CUS-006","CUS-007"]
        statuses_weights = [
            ("paid", 55), ("issued", 25), ("overdue", 15), ("draft", 5)
        ]

        for i in range(180):
            inv_date = date.today() - timedelta(days=180 - i)
            # 2-5 فواتير في اليوم
            daily_count = random.randint(1, 5)
            for j in range(daily_count):
                subtotal = self._rand_amount(5000, 80000)
                tax = round(subtotal * 0.14, 2)
                total = round(subtotal + tax, 2)

                # اختيار حالة مرجّحة
                rand = random.random() * 100
                cumulative = 0
                status = "paid"
                for s, w in statuses_weights:
                    cumulative += w
                    if rand <= cumulative:
                        status = s
                        break

                paid = total if status == "paid" else (
                    round(total * random.uniform(0.3, 0.7), 2) if status == "issued" else 0
                )

                invoices.append({
                    "id": f"{company['id']}-INV-{len(invoices)+1:05d}",
                    "tenant_id": company["id"],
                    "invoice_number": f"INV-{date.today().year}-{len(invoices)+1:05d}",
                    "invoice_type": "sale",
                    "party_id": f"{company['id']}-{random.choice(customers)}",
                    "issue_date": str(inv_date),
                    "due_date": str(inv_date + timedelta(days=30)),
                    "subtotal": subtotal,
                    "tax_amount": tax,
                    "discount": 0,
                    "total": total,
                    "paid_amount": paid,
                    "status": status,
                    "currency": "EGP",
                })

        return invoices

    def _seed_purchase_orders(self, company: dict) -> List[dict]:
        orders = []
        suppliers = ["SUP-001","SUP-002","SUP-003","SUP-004","SUP-005"]
        statuses = ["pending","approved","received","pending","cancelled"]

        for i in range(25):
            order_date = date.today() - timedelta(days=random.randint(1, 60))
            total = self._rand_amount(20000, 200000)
            status = statuses[i % len(statuses)]
            orders.append({
                "id": f"{company['id']}-PO-{i+1:04d}",
                "tenant_id": company["id"],
                "po_number": f"PO-{date.today().year}-{i+1:04d}",
                "supplier_id": f"{company['id']}-{random.choice(suppliers)}",
                "order_date": str(order_date),
                "expected_date": str(order_date + timedelta(days=7)),
                "total": round(total, 2),
                "items_count": random.randint(2, 12),
                "status": status,
                "notes": "أمر شراء دوري" if i % 3 == 0 else "",
            })
        return orders

    def _seed_fleet(self, company: dict) -> List[dict]:
        if company["sector"] not in ("distribution", "construction"):
            return []

        vehicles = [
            ("TRK-01", "أ ب ج ١٢٣٤", "شاحنة كبيرة",   30.0622, 31.2357, "القاهرة",     "active",      85, 18, 480),
            ("TRK-02", "د هـ و ٥٦٧٨", "فان توزيع",     29.9856, 31.1234, "الجيزة",      "active",      62, 12, 310),
            ("TRK-03", "ز ح ط ٩١٠١", "فان توزيع",     31.1975, 29.8964, "الإسكندرية", "maintenance", 40,  9, 220),
            ("TRK-04", "ي ك ل ١١٢٢", "شاحنة صغيرة",  30.7865, 31.9876, "المنصورة",    "active",      78, 15, 390),
            ("TRK-05", "م ن س ٣٣٤٤", "موتوسيكل",     30.0444, 31.2345, "شبرا",         "active",      95, 22, 180),
            ("TRK-06", "ع غ ف ٥٥٦٦", "فان توزيع",     None,    None,    None,           "idle",         20,  0,   0),
        ]
        return [
            {
                "id": f"{company['id']}-{v[0]}",
                "tenant_id": company["id"],
                "vehicle_code": v[0],
                "plate_number": v[1],
                "vehicle_type": v[2],
                "gps_lat": v[3],
                "gps_lng": v[4],
                "current_area": v[5],
                "status": v[6],
                "fuel_level": v[7],
                "deliveries_today": v[8],
                "km_today": v[9],
                "next_maintenance": str(date.today() + timedelta(days=random.randint(5, 30))),
            }
            for v in vehicles
        ]

    def _seed_journal_entries(self, company: dict) -> List[dict]:
        entries = []
        types = ["auto_sales_invoice","auto_purchase_invoice","auto_payroll","manual"]
        descriptions = [
            "فاتورة مبيعات شهرية",
            "استلام بضاعة من المورد",
            "صرف رواتب الشهر",
            "مصاريف تشغيلية",
            "تحصيل من العملاء",
            "دفع للموردين",
        ]
        for i in range(60):
            entry_date = date.today() - timedelta(days=60 - i)
            amount = self._rand_amount(5000, 150000)
            entries.append({
                "id": f"{company['id']}-JV-{i+1:05d}",
                "tenant_id": company["id"],
                "entry_number": f"JV-{date.today().year}-{i+1:06d}",
                "entry_date": str(entry_date),
                "entry_type": random.choice(types),
                "description": random.choice(descriptions),
                "total_debit": round(amount, 2),
                "total_credit": round(amount, 2),
                "status": "posted",
                "lines": [
                    {"account_code": "1130", "account_name": "العملاء",        "debit": round(amount, 2), "credit": 0},
                    {"account_code": "4110", "account_name": "إيرادات مبيعات","debit": 0, "credit": round(amount * 0.877, 2)},
                    {"account_code": "2120", "account_name": "ض.ق.م محصلة",   "debit": 0, "credit": round(amount * 0.123, 2)},
                ],
            })
        return entries

    def _seed_projects(self, company: dict) -> List[dict]:
        if company["sector"] != "construction":
            return []
        return [
            {"id": f"{company['id']}-PRJ-001", "name": "برج القاهرة الجديد",    "client": "شركة الإعمار",  "contract": 12000000, "completed_pct": 65, "status": "active",   "start": "2025-09-01", "end": "2026-12-31"},
            {"id": f"{company['id']}-PRJ-002", "name": "مجمع سكني الشيخ زايد", "client": "المطور الأول",  "contract": 8500000,  "completed_pct": 40, "status": "active",   "start": "2025-11-01", "end": "2027-06-30"},
            {"id": f"{company['id']}-PRJ-003", "name": "مصنع التجمع الخامس",    "client": "شركة الصناعة", "contract": 5200000,  "completed_pct": 90, "status": "active",   "start": "2025-06-01", "end": "2026-06-30"},
            {"id": f"{company['id']}-PRJ-004", "name": "مدرسة دولية 6 أكتوبر",  "client": "وزارة التعليم","contract": 3800000,  "completed_pct":100, "status": "completed","start": "2024-01-01", "end": "2025-12-31"},
        ]

    def _calc_kpis(self, company: dict) -> dict:
        multipliers = {
            "distribution": 1.0,
            "hospital": 0.6,
            "construction": 1.8,
            "manufacturing": 0.9,
        }
        m = multipliers.get(company["sector"], 1.0)
        return {
            "revenue_month":      round(self._rand_amount(800000, 1500000) * m, 0),
            "revenue_ytd":        round(self._rand_amount(5000000, 12000000) * m, 0),
            "invoices_today":     random.randint(12, 80),
            "invoices_month":     random.randint(200, 800),
            "total_receivables":  round(self._rand_amount(200000, 800000) * m, 0),
            "overdue_receivables":round(self._rand_amount(30000, 150000) * m, 0),
            "total_payables":     round(self._rand_amount(100000, 400000) * m, 0),
            "cash_on_hand":       round(self._rand_amount(50000, 200000) * m, 0),
            "bank_balance":       round(self._rand_amount(300000, 900000) * m, 0),
            "employees_active":   len([e for e in range(10) if e != 4]),
            "employees_total":    10,
            "fleet_active":       5 if company["sector"] == "distribution" else 2,
            "fleet_total":        6 if company["sector"] == "distribution" else 3,
            "stock_value":        round(self._rand_amount(500000, 2000000) * m, 0),
            "growth_mom":         round(random.uniform(-5, 25), 1),
        }

    def _seed_alerts(self, company: dict) -> List[dict]:
        base_alerts = [
            {"type": "stock_critical",  "sev": "critical", "icon": "🔴",
             "title": "مخزون حرج",         "msg": "٣ أصناف وصلت للصفر — إعادة طلب فورية",    "time": "منذ ٢٢ د"},
            {"type": "overdue_invoice", "sev": "high",     "icon": "🟡",
             "title": "فاتورة متأخرة",     "msg": "شركة الخليج — ١٢٢,٠٠٠ جنيه — متأخرة ٤٥ يوم","time": "منذ ١ س"},
            {"type": "vat_due",         "sev": "medium",   "icon": "🟣",
             "title": "موعد ض.ق.م",        "msg": "الإقرار الشهري — التسليم: ١٥ مايو",         "time": "منذ ٣ س"},
            {"type": "cash_flow",       "sev": "high",     "icon": "⚠️",
             "title": "تحذير سيولة",       "msg": "السيولة الحالية تكفي لـ ٣٢ يوم",            "time": "منذ ٢ س"},
            {"type": "leave_expiry",    "sev": "low",      "icon": "🔵",
             "title": "إجازات تنتهي",       "msg": "٣ موظفين — إجازاتهم تنتهي هذا الأسبوع",   "time": "منذ ٥ س"},
            {"type": "fleet_maint",     "sev": "medium",   "icon": "🔧",
             "title": "صيانة أسطول",        "msg": "TRK-03 — موعد الصيانة الدورية غداً",       "time": "منذ ٤ س"},
        ]
        return base_alerts

    def _seed_chart_data(self) -> dict:
        months = ["أكتوبر","نوفمبر","ديسمبر","يناير","فبراير","مارس","أبريل","مايو"]
        base = random.randint(600000, 900000)
        sales = []
        purchases = []
        for i, m in enumerate(months):
            growth = 1 + (i * 0.02) + random.uniform(-0.05, 0.08)
            s = round(base * growth)
            p = round(s * random.uniform(0.55, 0.72))
            sales.append({"month": m, "value": s})
            purchases.append({"month": m, "value": p})
        return {"sales": sales, "purchases": purchases}

    async def get_reset_info(self) -> dict:
        global _seed_time
        next_reset = (_seed_time + timedelta(hours=24)) if _seed_time else None
        return {
            "last_seeded": _seed_time.isoformat() if _seed_time else None,
            "next_reset": next_reset.isoformat() if next_reset else None,
            "companies": len(_store),
        }


# ── Global store accessor ──────────────────────────────────
def get_company_data(company_id: str) -> dict:
    return _store.get(company_id, {})


def get_all_companies() -> List[dict]:
    return [v["company"] for v in _store.values()]
