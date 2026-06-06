# BE Unlimited ERP — Demo Server
## demo.be-unlimited.com

### Quick Start

```bash
# 1. Clone
git clone https://github.com/your-org/be-unlimited-erp
cd be-unlimited-demo

# 2. Install
pip install fastapi uvicorn

# 3. Run
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# API: http://localhost:8000
# Docs: http://localhost:8000/api/docs
```

---

### Demo Accounts

| الشركة | Username | Password | القطاع |
|--------|----------|----------|--------|
| مجموعة النيل للتوزيع | `admin` | `demo2026` | توزيع |
| مستشفى النور | `doctor` | `demo2026` | مستشفيات |
| شركة الدلتا للمقاولات | `pm` | `demo2026` | مقاولات |
| مصنع الأمل | `plant` | `demo2026` | تصنيع |

---

### API Endpoints

```
GET  /                          → نظرة عامة
GET  /health                    → فحص الصحة
GET  /api/v1/companies          → كل الشركات
POST /api/v1/auth/login         → تسجيل دخول
GET  /api/v1/dashboard/kpis     → KPIs
GET  /api/v1/sales/invoices     → الفواتير
GET  /api/v1/warehouse/products → المخزون
GET  /api/v1/hr/employees       → الموظفون
GET  /api/v1/hr/payroll/preview → كشف الرواتب
GET  /api/v1/fleet/vehicles     → الأسطول
GET  /api/v1/accounting/trial-balance → ميزان المراجعة
GET  /api/v1/accounting/profit-loss   → قائمة الدخل
GET  /api/v1/ai/insights        → تحليل ذكي
```

---

### Docker

```yaml
# docker-compose.yml
version: "3.9"
services:
  demo:
    build: .
    ports:
      - "8000:8000"
    command: uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

---

### Notes
- البيانات in-memory — لا تحتاج DB
- Auto-reset كل 24 ساعة
- Rate limiting: 100 req/min
