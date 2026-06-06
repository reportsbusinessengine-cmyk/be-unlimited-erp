"""
Arabic AI ERP Assistant — المساعد الذكي للـ ERP
================================================
مساعد AI يفهم:
- محاسبة مصرية (ض.ق.م، خصم وإضافة، ETA)
- مخزون وتوزيع
- مبيعات ومشتريات
- موارد بشرية ورواتب
- صلاحيات المستخدم

قاعدة الأمان:
  AI → Service Layer → Authorized Queries → DB
  AI لا يصل لـ DB مباشرة أبداً

الاستخدام:
  "كام مديونية عملاء القاهرة فوق 90 يوم؟"
  "أي منتج على وشك ينفد؟"
  "اعمل تقرير المبيعات الشهر ده"
  "فيه إيه قيود غريبة في الحسابات؟"
"""

import json
import logging
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
#  AUTHORIZED DATA SERVICE LAYER
#  AI تطلب → Service يجلب → DB تُنفَّذ
# ══════════════════════════════════════════════════════════

class ERPDataService:
    """
    الطبقة الوسيطة الآمنة بين AI والـ Database.
    تطبق صلاحيات المستخدم على كل استعلام.
    """

    def __init__(self, db, tenant_id: str, user_role: str):
        self.db = db
        self.tenant_id = tenant_id
        self.user_role = user_role

    def _check_permission(self, required: str) -> bool:
        """تحقق من صلاحية الوصول"""
        role_perms = {
            "super_admin": ["*"],
            "admin": ["sales", "purchases", "warehouse", "hr", "accounts", "fleet"],
            "manager": ["sales", "purchases", "warehouse", "fleet"],
            "accountant": ["accounts", "sales", "purchases"],
            "sales_rep": ["sales"],
            "warehouse_mgr": ["warehouse"],
            "hr_officer": ["hr"],
            "viewer": ["dashboard"],
        }
        perms = role_perms.get(self.user_role, [])
        return "*" in perms or required in perms

    async def get_sales_summary(self, days: int = 30) -> Dict:
        if not self._check_permission("sales"):
            return {"error": "ليس لديك صلاحية عرض بيانات المبيعات"}
        try:
            from sqlalchemy import select, func
            from app.models.all_models import Invoice, Party

            cutoff = date.today() - timedelta(days=days)
            result = await self.db.execute(
                select(
                    func.count(Invoice.id).label("count"),
                    func.coalesce(func.sum(Invoice.total), 0).label("total"),
                    func.coalesce(func.sum(Invoice.paid_amount), 0).label("paid"),
                ).where(
                    Invoice.tenant_id == self.tenant_id,
                    Invoice.invoice_type == "sale",
                    Invoice.issue_date >= cutoff,
                )
            )
            row = result.first()
            return {
                "period_days": days,
                "invoices_count": int(row.count),
                "total_revenue": float(row.total),
                "total_collected": float(row.paid),
                "outstanding": float(row.total) - float(row.paid),
            }
        except Exception as e:
            return {"error": str(e)}

    async def get_receivables_aging(self, min_days: int = 0) -> Dict:
        if not self._check_permission("accounts"):
            return {"error": "ليس لديك صلاحية عرض الحسابات"}
        try:
            from sqlalchemy import select
            from app.models.all_models import Invoice, Party

            today = date.today()
            result = await self.db.scalars(
                select(Invoice).where(
                    Invoice.tenant_id == self.tenant_id,
                    Invoice.invoice_type == "sale",
                    Invoice.status.in_(["issued"]),
                    Invoice.due_date.isnot(None),
                )
            )
            invoices = result.all()

            aging = {"0-30": 0, "31-60": 0, "61-90": 0, "90+": 0}
            total_outstanding = 0
            details = []

            for inv in invoices:
                outstanding = float(inv.total - inv.paid_amount)
                if outstanding <= 0:
                    continue
                days_overdue = (today - inv.due_date).days
                if days_overdue < min_days:
                    continue

                total_outstanding += outstanding
                if days_overdue <= 30:
                    aging["0-30"] += outstanding
                elif days_overdue <= 60:
                    aging["31-60"] += outstanding
                elif days_overdue <= 90:
                    aging["61-90"] += outstanding
                else:
                    aging["90+"] += outstanding

                party = await self.db.get(Party, inv.party_id) if inv.party_id else None
                details.append({
                    "invoice": inv.invoice_number,
                    "customer": party.name if party else "غير معروف",
                    "amount": round(outstanding, 2),
                    "days_overdue": days_overdue,
                })

            return {
                "total_outstanding": round(total_outstanding, 2),
                "aging": {k: round(v, 2) for k, v in aging.items()},
                "invoices_count": len(details),
                "details": sorted(details, key=lambda x: x["days_overdue"], reverse=True)[:20],
            }
        except Exception as e:
            return {"error": str(e)}

    async def get_stock_status(self) -> Dict:
        if not self._check_permission("warehouse"):
            return {"error": "ليس لديك صلاحية عرض المخزون"}
        try:
            from sqlalchemy import select, func
            from app.models.all_models import Product, StockItem

            products = await self.db.scalars(
                select(Product).where(
                    Product.tenant_id == self.tenant_id,
                    Product.is_active == True,
                )
            )

            critical = []
            low = []
            healthy = 0
            total_value = Decimal("0")

            for p in products.all():
                qty = await self.db.scalar(
                    select(func.coalesce(func.sum(StockItem.quantity), 0))
                    .where(StockItem.product_id == p.id, StockItem.tenant_id == self.tenant_id)
                ) or Decimal("0")

                total_value += qty * (p.cost_price or Decimal("0"))

                if float(qty) <= 0:
                    critical.append({"sku": p.sku, "name": p.name, "qty": 0})
                elif float(qty) <= p.reorder_level:
                    low.append({"sku": p.sku, "name": p.name, "qty": float(qty), "reorder": p.reorder_level})
                else:
                    healthy += 1

            return {
                "critical_count": len(critical),
                "low_count": len(low),
                "healthy_count": healthy,
                "total_stock_value": float(total_value),
                "critical_items": critical[:10],
                "low_items": low[:10],
            }
        except Exception as e:
            return {"error": str(e)}

    async def get_hr_summary(self) -> Dict:
        if not self._check_permission("hr"):
            return {"error": "ليس لديك صلاحية عرض بيانات الموارد البشرية"}
        try:
            from sqlalchemy import select, func
            from app.models.all_models import Employee

            total = await self.db.scalar(
                select(func.count()).where(
                    Employee.tenant_id == self.tenant_id,
                )
            ) or 0
            active = await self.db.scalar(
                select(func.count()).where(
                    Employee.tenant_id == self.tenant_id,
                    Employee.status == "active",
                )
            ) or 0
            on_leave = await self.db.scalar(
                select(func.count()).where(
                    Employee.tenant_id == self.tenant_id,
                    Employee.status == "leave",
                )
            ) or 0
            total_salaries = await self.db.scalar(
                select(func.coalesce(func.sum(Employee.base_salary), 0))
                .where(
                    Employee.tenant_id == self.tenant_id,
                    Employee.status == "active",
                )
            ) or 0

            return {
                "total_employees": total,
                "active": active,
                "on_leave": on_leave,
                "monthly_salaries": float(total_salaries),
            }
        except Exception as e:
            return {"error": str(e)}

    async def get_fleet_status(self) -> Dict:
        if not self._check_permission("fleet"):
            return {"error": "ليس لديك صلاحية عرض بيانات الأسطول"}
        try:
            from sqlalchemy import select, func
            from app.models.all_models import Vehicle

            result = await self.db.scalars(
                select(Vehicle).where(Vehicle.tenant_id == self.tenant_id)
            )
            vehicles = result.all()
            active = [v for v in vehicles if v.status == "active"]
            maintenance = [v for v in vehicles if v.status == "maintenance"]
            idle = [v for v in vehicles if v.status == "idle"]

            return {
                "total": len(vehicles),
                "active": len(active),
                "maintenance": len(maintenance),
                "idle": len(idle),
                "active_vehicles": [
                    {"code": v.vehicle_code, "area": v.current_area}
                    for v in active[:5]
                ],
            }
        except Exception as e:
            return {"error": str(e)}

    async def get_cash_position(self) -> Dict:
        if not self._check_permission("accounts"):
            return {"error": "ليس لديك صلاحية عرض الحسابات"}
        try:
            from sqlalchemy import select, func
            from app.models.accounting_models import Account, JournalLine, JournalEntry

            async def acc_balance(code: str) -> float:
                result = await self.db.execute(
                    select(
                        func.coalesce(func.sum(JournalLine.debit_amount), 0).label("dr"),
                        func.coalesce(func.sum(JournalLine.credit_amount), 0).label("cr"),
                    )
                    .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
                    .join(Account, JournalLine.account_id == Account.id)
                    .where(
                        JournalLine.tenant_id == self.tenant_id,
                        Account.code == code,
                        JournalEntry.status == "posted",
                    )
                )
                row = result.first()
                dr = float(row.dr) if row else 0
                cr = float(row.cr) if row else 0
                return round(dr - cr, 2)

            cash  = await acc_balance("1110")
            bank  = await acc_balance("1120")
            total = cash + bank

            return {
                "cash_on_hand": cash,
                "bank_balance": bank,
                "total_liquid": total,
                "currency": "EGP",
            }
        except Exception as e:
            return {"error": str(e)}


# ══════════════════════════════════════════════════════════
#  INTENT PARSER — يفهم سؤال المستخدم
# ══════════════════════════════════════════════════════════

class IntentParser:
    """
    يحدد نية المستخدم من سؤاله ويستدعي الـ Service المناسبة
    بدون Claude API — Rule-based للأسئلة الشائعة
    """

    INTENTS = {
        "sales_summary": [
            "مبيعات", "فواتير", "إيرادات", "revenue", "مبيع",
            "مبيعاتي", "مبيعات اليوم", "مبيعات الشهر"
        ],
        "receivables": [
            "مديونية", "ديون", "عملاء", "متأخر", "محصلة",
            "أعمار", "90 يوم", "فواتير متأخرة", "تحصيل"
        ],
        "stock_status": [
            "مخزون", "المخزون", "ينفد", "نفاد", "صنف", "أصناف",
            "مستودع", "inventory", "stock", "بضاعة"
        ],
        "hr_summary": [
            "موظف", "موظفين", "رواتب", "إجازة", "حضور", "hr",
            "موارد بشرية", "عمالة"
        ],
        "fleet_status": [
            "أسطول", "سيارة", "مركبة", "سائق", "توزيع",
            "عربيات", "fleet", "delivery"
        ],
        "cash_position": [
            "كاش", "سيولة", "نقدية", "صندوق", "بنك",
            "cash", "رصيد", "سيولة نقدية"
        ],
    }

    def parse(self, question: str) -> Optional[str]:
        """تحديد نوع السؤال"""
        question_lower = question.lower()
        for intent, keywords in self.INTENTS.items():
            for kw in keywords:
                if kw in question_lower:
                    return intent
        return None

    def extract_days(self, question: str) -> int:
        """استخراج عدد الأيام من السؤال"""
        import re
        patterns = [
            (r"(\d+)\s*(?:يوم|day)", lambda m: int(m.group(1))),
            (r"أسبوع|week", lambda m: 7),
            (r"شهر|month", lambda m: 30),
            (r"ربع|quarter", lambda m: 90),
            (r"سنة|year", lambda m: 365),
        ]
        for pattern, extractor in patterns:
            m = re.search(pattern, question, re.IGNORECASE)
            if m:
                return extractor(m)
        return 30   # افتراضي


# ══════════════════════════════════════════════════════════
#  AI ASSISTANT — Claude-powered
# ══════════════════════════════════════════════════════════

class ERPAssistant:
    """
    المساعد الذكي — يستخدم Claude API لفهم الأسئلة المعقدة
    ويستدعي Service Layer للبيانات
    """

    SYSTEM_PROMPT = """أنت مساعد ERP ذكي متخصص في:
- المحاسبة المصرية (ض.ق.م 14%، خصم وإضافة، EتA)
- إدارة المخزون والتوزيع
- المبيعات والمشتريات
- الموارد البشرية والرواتب
- تحليل البيانات المالية

قواعد مهمة:
1. أجب دائماً بالعربية بوضوح ودقة
2. قدم أرقاماً محددة من البيانات المتاحة
3. أضف توصيات عملية قابلة للتنفيذ
4. نبّه للمخاطر والمشاكل المحتملة
5. لا تخمن — إذا البيانات غير متاحة، قل ذلك بوضوح

البيانات المالية بالجنيه المصري (EGP).
"""

    def __init__(self, db, tenant_id: str, user_id: str, user_role: str):
        self.db = db
        self.tenant_id = tenant_id
        self.user_id = user_id
        self.user_role = user_role
        self.service = ERPDataService(db, tenant_id, user_role)
        self.parser = IntentParser()

    async def _gather_context(self, question: str) -> Dict[str, Any]:
        """جمع البيانات ذات الصلة بالسؤال"""
        context = {}
        intent = self.parser.parse(question)
        days = self.parser.extract_days(question)

        if intent == "sales_summary" or not intent:
            context["sales"] = await self.service.get_sales_summary(days)
        if intent == "receivables" or not intent:
            context["receivables"] = await self.service.get_receivables_aging()
        if intent == "stock_status":
            context["stock"] = await self.service.get_stock_status()
        if intent == "hr_summary":
            context["hr"] = await self.service.get_hr_summary()
        if intent == "fleet_status":
            context["fleet"] = await self.service.get_fleet_status()
        if intent == "cash_position":
            context["cash"] = await self.service.get_cash_position()

        # دايماً أضف السيولة
        if "cash" not in context:
            context["cash"] = await self.service.get_cash_position()

        return context

    async def ask(self, question: str, use_claude: bool = True) -> Dict[str, Any]:
        """السؤال الرئيسي — يجلب البيانات ثم يجيب"""
        start = datetime.now()

        # 1. جمع البيانات
        context = await self._gather_context(question)

        # 2. إذا Claude API متاح
        if use_claude:
            try:
                response = await self._ask_claude(question, context)
                return {
                    "answer": response,
                    "context": context,
                    "model": "claude-sonnet",
                    "response_time_ms": int((datetime.now() - start).total_seconds() * 1000),
                    "question": question,
                }
            except Exception as e:
                logger.error(f"Claude API error: {e}")

        # 3. Fallback: إجابة بناءً على البيانات مباشرة
        answer = self._rule_based_answer(question, context)
        return {
            "answer": answer,
            "context": context,
            "model": "rule_based",
            "response_time_ms": int((datetime.now() - start).total_seconds() * 1000),
            "question": question,
        }

    async def _ask_claude(self, question: str, context: Dict) -> str:
        """استدعاء Claude API"""
        import httpx

        context_str = json.dumps(context, ensure_ascii=False, indent=2, default=str)

        messages = [
            {
                "role": "user",
                "content": f"""البيانات المتاحة من النظام:
{context_str}

سؤال المستخدم: {question}

أجب بناءً على البيانات أعلاه فقط. كن دقيقاً ومحدداً."""
            }
        ]

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "Content-Type": "application/json",
                    "anthropic-version": "2023-06-01",
                },
                json={
                    "model": "claude-sonnet-4-20250514",
                    "max_tokens": 1000,
                    "system": self.SYSTEM_PROMPT,
                    "messages": messages,
                }
            )

        if response.status_code != 200:
            raise Exception(f"Claude API error: {response.status_code}")

        data = response.json()
        return data["content"][0]["text"]

    def _rule_based_answer(self, question: str, context: Dict) -> str:
        """إجابة قاعدية بدون AI لو Claude غير متاح"""
        parts = []

        if "sales" in context and "error" not in context["sales"]:
            s = context["sales"]
            parts.append(
                f"📈 المبيعات ({s['period_days']} يوم): "
                f"{s['total_revenue']:,.0f} جنيه — "
                f"{s['invoices_count']} فاتورة — "
                f"محصّل: {s['total_collected']:,.0f} — "
                f"متبقي: {s['outstanding']:,.0f}"
            )

        if "receivables" in context and "error" not in context["receivables"]:
            r = context["receivables"]
            parts.append(
                f"💰 المديونية: {r['total_outstanding']:,.0f} جنيه — "
                f"فوق 90 يوم: {r['aging'].get('90+', 0):,.0f} جنيه"
            )

        if "stock" in context and "error" not in context["stock"]:
            st = context["stock"]
            parts.append(
                f"📦 المخزون: {st['critical_count']} صنف حرج — "
                f"{st['low_count']} منخفض — قيمة: {st['total_stock_value']:,.0f} جنيه"
            )

        if "cash" in context and "error" not in context["cash"]:
            c = context["cash"]
            parts.append(
                f"💵 السيولة: صندوق {c['cash_on_hand']:,.0f} + بنك {c['bank_balance']:,.0f} = {c['total_liquid']:,.0f} جنيه"
            )

        if not parts:
            return "لم أتمكن من استرداد البيانات المطلوبة. تحقق من صلاحياتك أو حاول مرة أخرى."

        return "\n".join(parts)

    async def save_interaction(self, question: str, answer: str, rating: Optional[int] = None):
        """حفظ المحادثة للتحسين المستمر"""
        pass   # يمكن الإضافة لاحقاً في جدول ai_interactions


# ══════════════════════════════════════════════════════════
#  SMART ALERTS ENGINE
# ══════════════════════════════════════════════════════════

class SmartAlertsEngine:
    """
    تنبيهات ذكية استباقية — تتوقع المشاكل قبل حدوثها
    """

    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id

    async def run_all_checks(self, db) -> List[Dict]:
        """تشغيل كل فحوصات التنبيهات الذكية"""
        import asyncio
        results = await asyncio.gather(
            self._check_cash_flow_risk(db),
            self._check_collection_delays(db),
            self._check_payroll_upcoming(db),
            self._check_tax_deadlines(db),
            self._check_vendor_concentration(db),
            return_exceptions=True
        )
        alerts = []
        for r in results:
            if isinstance(r, list):
                alerts.extend(r)
        return sorted(alerts, key=lambda x: {"critical": 0, "high": 1, "medium": 2, "low": 3}[x["severity"]])

    async def _check_cash_flow_risk(self, db) -> List[Dict]:
        alerts = []
        try:
            service = ERPDataService(db, self.tenant_id, "admin")
            cash = await service.get_cash_position()
            sales = await service.get_sales_summary(30)
            receivables = await service.get_receivables_aging()

            if "error" in cash:
                return []

            total_liquid = cash.get("total_liquid", 0)
            monthly_expenses_est = sales.get("total_revenue", 0) * 0.6

            if monthly_expenses_est > 0:
                months_of_runway = total_liquid / monthly_expenses_est
                if months_of_runway < 1:
                    alerts.append({
                        "type": "cash_flow_risk",
                        "severity": "critical",
                        "title": "خطر نقص السيولة",
                        "message": f"السيولة الحالية {total_liquid:,.0f} جنيه تكفي لأقل من شهر بناءً على معدل الإنفاق",
                        "action": "أسرع في تحصيل الديون وأجّل المصروفات غير الضرورية",
                        "data": {"liquid": total_liquid, "monthly_burn": monthly_expenses_est},
                    })
                elif months_of_runway < 2:
                    alerts.append({
                        "type": "cash_flow_risk",
                        "severity": "high",
                        "title": "تحذير سيولة",
                        "message": f"السيولة تكفي لـ {months_of_runway:.1f} شهر فقط",
                        "action": "راجع جدول التحصيل والمدفوعات القادمة",
                        "data": {"liquid": total_liquid, "months_runway": round(months_of_runway, 1)},
                    })
        except Exception as e:
            logger.error(f"Cash flow check: {e}")
        return alerts

    async def _check_collection_delays(self, db) -> List[Dict]:
        alerts = []
        try:
            service = ERPDataService(db, self.tenant_id, "admin")
            rec = await service.get_receivables_aging()
            if "error" in rec:
                return []

            over_90 = rec["aging"].get("90+", 0)
            total = rec["total_outstanding"]
            if total > 0 and over_90 / total > 0.3:
                alerts.append({
                    "type": "collection_delay",
                    "severity": "high",
                    "title": "تأخر تحصيلات",
                    "message": f"{over_90:,.0f} جنيه ({over_90/total*100:.0f}٪) من المديونية متأخر أكثر من 90 يوم",
                    "action": "تواصل مع العملاء المتأخرين فوراً وفكر في إجراءات قانونية للمتعذر تحصيله",
                    "data": {"over_90": over_90, "pct": round(over_90/total*100, 1)},
                })
        except Exception as e:
            logger.error(f"Collection check: {e}")
        return alerts

    async def _check_payroll_upcoming(self, db) -> List[Dict]:
        alerts = []
        try:
            today = date.today()
            if today.day >= 25:
                service = ERPDataService(db, self.tenant_id, "admin")
                hr = await service.get_hr_summary()
                cash = await service.get_cash_position()
                if "error" not in hr and "error" not in cash:
                    payroll_est = hr.get("monthly_salaries", 0) * 1.2
                    liquid = cash.get("total_liquid", 0)
                    if liquid < payroll_est:
                        alerts.append({
                            "type": "payroll_risk",
                            "severity": "critical",
                            "title": "خطر صرف الرواتب",
                            "message": f"الرواتب المقدرة {payroll_est:,.0f} جنيه أكثر من السيولة المتاحة {liquid:,.0f} جنيه",
                            "action": "حصّل الديون أو رتب تسهيل بنكي قبل نهاية الشهر",
                            "data": {"payroll": payroll_est, "liquid": liquid},
                        })
        except Exception as e:
            logger.error(f"Payroll check: {e}")
        return alerts

    async def _check_tax_deadlines(self, db) -> List[Dict]:
        alerts = []
        today = date.today()
        # الإقرار الضريبي في 15 من كل شهر
        if today.day >= 10:
            days_left = 15 - today.day
            if 0 <= days_left <= 5:
                alerts.append({
                    "type": "tax_deadline",
                    "severity": "high" if days_left <= 2 else "medium",
                    "title": f"موعد إقرار ض.ق.م — {days_left} {'أيام' if days_left > 1 else 'يوم'}",
                    "message": f"موعد تقديم إقرار ضريبة القيمة المضافة خلال {days_left} يوم",
                    "action": "راجع حسابات ض.ق.م وقدم الإقرار على بوابة مصلحة الضرائب",
                    "data": {"deadline_day": 15, "days_left": days_left},
                })
        return alerts

    async def _check_vendor_concentration(self, db) -> List[Dict]:
        alerts = []
        try:
            from sqlalchemy import select, func
            from app.models.all_models import Invoice

            cutoff = date.today() - timedelta(days=90)
            result = await db.execute(
                select(
                    Invoice.party_id,
                    func.sum(Invoice.total).label("total"),
                ).where(
                    Invoice.tenant_id == self.tenant_id,
                    Invoice.invoice_type == "purchase",
                    Invoice.issue_date >= cutoff,
                ).group_by(Invoice.party_id)
                .order_by(func.sum(Invoice.total).desc())
            )
            rows = result.all()
            if not rows:
                return []

            total_purchases = sum(float(r.total) for r in rows)
            if total_purchases > 0 and rows:
                top_vendor_pct = float(rows[0].total) / total_purchases * 100
                if top_vendor_pct > 70:
                    alerts.append({
                        "type": "vendor_concentration",
                        "severity": "medium",
                        "title": "تركز عالي في المشتريات",
                        "message": f"مورد واحد يمثل {top_vendor_pct:.0f}٪ من مشترياتك — خطر الاعتماد على مورد واحد",
                        "action": "تنويع قاعدة الموردين يقلل المخاطر ويرفع القدرة التفاوضية",
                        "data": {"top_vendor_pct": round(top_vendor_pct, 1)},
                    })
        except Exception as e:
            logger.error(f"Vendor concentration: {e}")
        return alerts


# ══════════════════════════════════════════════════════════
#  API ENDPOINTS
# ══════════════════════════════════════════════════════════

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from app.db.session import get_db
from app.core.permissions import get_current_user_payload
from app.core.security import get_current_user_payload
from sqlalchemy.ext.asyncio import AsyncSession

assistant_router = APIRouter(prefix="/ai/assistant", tags=["AI — ERP Assistant"])
alerts_router    = APIRouter(prefix="/ai/alerts",    tags=["AI — Smart Alerts"])


class AskRequest(BaseModel):
    question: str
    use_claude: bool = True


@assistant_router.post("/ask")
async def ask_assistant(
    body: AskRequest,
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """
    اسأل المساعد الذكي أي سؤال عن بيانات شركتك
    
    أمثلة:
    - "كام إجمالي مبيعاتنا الشهر الماضي؟"
    - "أي عملاء متأخرين في السداد أكثر من 90 يوم؟"
    - "المخزون عندنا على ما يرام؟"
    - "السيولة النقدية كيف؟"
    """
    assistant = ERPAssistant(
        db=db,
        tenant_id=payload["tenant"],
        user_id=payload["sub"],
        user_role=payload.get("role", "viewer"),
    )
    return await assistant.ask(body.question, body.use_claude)


@assistant_router.get("/quick-summary")
async def quick_summary(
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """ملخص سريع لأهم مؤشرات الشركة"""
    service = ERPDataService(db, payload["tenant"], payload.get("role", "viewer"))
    role = payload.get("role", "viewer")

    data = {}
    if role in ("admin", "manager", "accountant", "super_admin"):
        data["sales_30d"]    = await service.get_sales_summary(30)
        data["cash"]         = await service.get_cash_position()
        data["receivables"]  = await service.get_receivables_aging(30)
    if role in ("admin", "warehouse_mgr", "manager", "super_admin"):
        data["stock"]        = await service.get_stock_status()
    if role in ("admin", "manager", "super_admin"):
        data["fleet"]        = await service.get_fleet_status()
    if role in ("admin", "hr_officer", "super_admin"):
        data["hr"]           = await service.get_hr_summary()

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "role": role,
        "summary": data,
    }


@alerts_router.get("/smart")
async def smart_alerts(
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """التنبيهات الذكية الاستباقية"""
    engine = SmartAlertsEngine(payload["tenant"])
    alerts = await engine.run_all_checks(db)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_alerts": len(alerts),
        "critical": sum(1 for a in alerts if a["severity"] == "critical"),
        "high": sum(1 for a in alerts if a["severity"] == "high"),
        "alerts": alerts,
    }


@alerts_router.get("/cash-flow")
async def cash_flow_alert(
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """تحليل مخاطر التدفق النقدي"""
    engine = SmartAlertsEngine(payload["tenant"])
    alerts = await engine._check_cash_flow_risk(db)
    service = ERPDataService(db, payload["tenant"], payload.get("role", "viewer"))
    cash = await service.get_cash_position()
    sales = await service.get_sales_summary(30)
    receivables = await service.get_receivables_aging()

    return {
        "cash_position": cash,
        "incoming_30d": sales.get("outstanding", 0),
        "total_receivables": receivables.get("total_outstanding", 0),
        "alerts": alerts,
        "health": "critical" if alerts else "healthy",
    }
